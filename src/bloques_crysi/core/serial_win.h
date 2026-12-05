/*
 * serial_win.h — Comunicación serie con protocolo HIL binario (Windows).
 *
 * Se compila como parte de block_core.c (incluido inline).
 * Solo se activa si _WIN32 está definido.
 *
 * Protocolo:
 *   PC → MCU:  [0xAA] [0x55] [duty_hi] [duty_lo] [XOR]  (5 bytes)
 *   MCU → PC:  [0x41|0x55] [angle_hi] [angle_lo] [rpm_b0..b3] [XOR]  (8 bytes)
 *              [0x42] [volt_hi] [volt_lo] [XOR]                  (4 bytes, mV)
 *              [0xFE] [ina_ok] [XOR]                              (3 bytes)
 *   El primer byte es el sync de datos: 0x41 = firmware v2 (estimador
 *   nuevo + duty directo, el actual), 0x55 = firmware v1. Se aceptan ambos.
 *   0x42 = tensión del bus medida por el INA226 (cada ~100 ms).
 *   0xFE = latido: 1 = el INA226 responde, 0 = no (cada ~5 s).
 */
#ifndef SERIAL_WIN_H
#define SERIAL_WIN_H
#ifdef _WIN32
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#define HIL_SYNC_CMD   0xAA
#define HIL_SYNC_CMD2  0x55
#define HIL_SYNC_DATA_V1 0x55   /* firmware v1 (estimador viejo) */
#define HIL_SYNC_DATA_V2 0x41   /* firmware v2 (duty directo) — el actual */
#define HIL_SYNC_VOLT   0x42    /* tensión de bus INA226, mV */
#define HIL_SYNC_STATUS 0xFE    /* latido: INA226 presente */
#define HIL_CMD_LEN    5
#define HIL_DATA_LEN   8
#define HIL_VOLT_LEN   4
#define HIL_STATUS_LEN 3
#define HIL_PWM_FULL_SCALE 14399.0  /* escala completa del duty (protocolo PC) */
typedef struct {
  HANDLE hSerial;
  int    connected;
  float  angle_deg;
  float  rpm;
  uint16_t raw_angle;
  uint16_t volt_mv;       /* última tensión de bus (mV) */
  int      volt_valid;    /* 1 desde la primera trama 0x42 válida */
  int      ina_ok;        /* último latido 0xFE (1 = INA226 responde) */
  unsigned char rx[16];   /* FIFO de bytes recibidos (hasta 2 tramas) */
  int    rx_len;          /* bytes pendientes en rx */
  /* Para calcular RPM en PC con signo (dirección) a partir de raw_angle */
  uint16_t prev_raw_angle;
  int      prev_angle_valid;
  double   prev_time;
  /* Temporización para avanzar la simulación en tiempo real */
  LARGE_INTEGER qpc_freq;
  LARGE_INTEGER qpc_start;
  double        t_start;
} SerialHIL;
static int serial_open(SerialHIL *s, int com_port, int baudrate) {
  char portName[32];
  DCB dcbSerialParams = {0};
  COMMTIMEOUTS timeouts = {0};
  sprintf(portName, "\\\\.\\COM%d", com_port);
  /* FILE_SHARE_READ|WRITE: permite reabrir el puerto desde el mismo
     proceso (el 2º modelo de una prueba abría COMx mientras el 1er
     handle seguía vivo y fallaba → RPM 0 en la fase coast-down). */
  s->hSerial = CreateFileA(portName, GENERIC_READ | GENERIC_WRITE,
                           FILE_SHARE_READ | FILE_SHARE_WRITE,
                           NULL, OPEN_EXISTING, 0, NULL);
  if (s->hSerial == INVALID_HANDLE_VALUE) {
    s->connected = 0;
    return -1;
  }
  dcbSerialParams.DCBlength = sizeof(dcbSerialParams);
  if (!GetCommState(s->hSerial, &dcbSerialParams)) {
    CloseHandle(s->hSerial);
    s->connected = 0;
    return -2;
  }
  dcbSerialParams.BaudRate = (DWORD)baudrate;
  dcbSerialParams.ByteSize = 8;
  dcbSerialParams.StopBits = ONESTOPBIT;
  dcbSerialParams.Parity   = NOPARITY;
  if (!SetCommState(s->hSerial, &dcbSerialParams)) {
    CloseHandle(s->hSerial);
    s->connected = 0;
    return -3;
  }
  /* Timeouts: ReadFile retorna en max ~5ms si no llegan datos */
  timeouts.ReadIntervalTimeout         = MAXDWORD; /* retorna si hay algún dato */
  timeouts.ReadTotalTimeoutConstant    = 5;         /* 5 ms máximo total */
  timeouts.ReadTotalTimeoutMultiplier  = 0;
  timeouts.WriteTotalTimeoutConstant   = 50;
  timeouts.WriteTotalTimeoutMultiplier = 0;
  SetCommTimeouts(s->hSerial, &timeouts);
  /* Limpiar buffers */
  PurgeComm(s->hSerial, PURGE_RXCLEAR | PURGE_TXCLEAR);
  s->connected  = 1;
  s->angle_deg  = 0.0f;
  s->rpm        = 0.0f;
  s->raw_angle  = 0;
  s->volt_mv    = 0;
  s->volt_valid = 0;
  s->ina_ok     = 0;
  s->prev_raw_angle = 0;
  s->prev_angle_valid = 0;
  s->prev_time = 0.0;
  s->rx_len     = 0;
  return 0;
}
static void serial_close(SerialHIL *s) {
  if (s->connected) {
    /* Enviar duty = 0 (parar motor): [AA 55 00 00 xor] */
    unsigned char cmd[HIL_CMD_LEN];
    DWORD written;
    cmd[0] = HIL_SYNC_CMD;
    cmd[1] = HIL_SYNC_CMD2;
    cmd[2] = 0; cmd[3] = 0;
    cmd[4] = cmd[0] ^ cmd[1] ^ cmd[2] ^ cmd[3];
    WriteFile(s->hSerial, cmd, HIL_CMD_LEN, &written, NULL);
    CloseHandle(s->hSerial);
    s->connected = 0;
  }
}
/* Envía duty (±14399 cuentas PWM crudas) al MCU: [AA 55 hi lo xor] */
static int serial_send_duty(SerialHIL *s, int16_t duty) {
  unsigned char cmd[HIL_CMD_LEN];
  DWORD written;
  if (!s->connected) return -1;
  cmd[0] = HIL_SYNC_CMD;
  cmd[1] = HIL_SYNC_CMD2;
  cmd[2] = (unsigned char)((uint16_t)duty >> 8);
  cmd[3] = (unsigned char)((uint16_t)duty & 0xFF);
  cmd[4] = cmd[0] ^ cmd[1] ^ cmd[2] ^ cmd[3];
  if (!WriteFile(s->hSerial, cmd, HIL_CMD_LEN, &written, NULL))
    return -1;
  return (written == HIL_CMD_LEN) ? 0 : -1;
}
/* Lee una trama de datos del MCU. Retorna 0 si OK, -1 si fallo/timeout.
 *
 * La recepción es asíncrona: el MCU transmite una trama de 8 bytes cada
 * 2 ms mientras que la simulación avanza a su propio ritmo. Para no
 * desincronizarnos ("sync hunting" que producía tramas rotas cuando se
 * leía 1 byte por paso), acumulamos en un FIFO y buscamos la trama
 * completa dentro de él. Si sobran bytes de una trama previa los
 * descartamos hasta encontrar 0x55.
 *
 * RPM se calcula en PC a partir de raw_angle (AS5600 12-bit) para detectar
 * dirección correctamente: delta positivo = CW, negativo = CCW.
 */
static int serial_recv_data(SerialHIL *s) {
  DWORD bytesRead = 0;
  unsigned char xor_chk;
  int i;
  if (!s->connected) return -1;
  /* 1. Buscar una trama completa en lo que ya hay en el FIFO */
  for (i = 0; i < 2; i++) {
    for (;;) {
      unsigned char sync;
      int flen, j;
      if (s->rx_len < 3) break;
      sync = s->rx[0];
      if (sync == HIL_SYNC_DATA_V1 || sync == HIL_SYNC_DATA_V2) {
        flen = HIL_DATA_LEN;
      } else if (sync == HIL_SYNC_VOLT) {
        flen = HIL_VOLT_LEN;
      } else if (sync == HIL_SYNC_STATUS) {
        flen = HIL_STATUS_LEN;
      } else {
        /* Byte desconocido: descartar 1 y resincronizar */
        s->rx_len -= 1;
        memmove(s->rx, s->rx + 1, s->rx_len);
        continue;
      }
      if (s->rx_len < flen) break;   /* faltan bytes: leer más */
      /* Verificar checksum */
      xor_chk = 0;
      for (j = 0; j < flen - 1; j++) xor_chk ^= s->rx[j];
      if (xor_chk != s->rx[flen - 1]) {
        /* No era sync o checksum malo: descartar 1 byte y resincronizar */
        s->rx_len -= 1;
        memmove(s->rx, s->rx + 1, s->rx_len);
        continue;
      }
      if (sync == HIL_SYNC_VOLT) {
        s->volt_mv = ((uint16_t)s->rx[1] << 8) | s->rx[2];
        s->volt_valid = 1;
        s->ina_ok = 1;
        s->rx_len -= flen;
        if (s->rx_len > 0) memmove(s->rx, s->rx + flen, s->rx_len);
        continue;   /* seguir buscando la trama de datos 0x41 */
      }
      if (sync == HIL_SYNC_STATUS) {
        s->ina_ok = (s->rx[1] != 0);
        s->rx_len -= flen;
        if (s->rx_len > 0) memmove(s->rx, s->rx + flen, s->rx_len);
        continue;
      }
      /* Trama de datos 0x41/0x55 */
      {
        /* Decodificar raw_angle (0..4095) */
        uint16_t new_raw_angle = ((uint16_t)s->rx[1] << 8) | s->rx[2];
        s->raw_angle = new_raw_angle;
        s->angle_deg = (float)new_raw_angle * (360.0f / 4096.0f);

        /* La RPM viene calculada por el firmware (float, little-endian).
           Recalcularla en el PC desde deltas de ángulo daba picos enormes
           cuando el FIFO entregaba varias tramas seguidas: el dt medido
           colapsaba a ~0 y la RPM se disparaba. */
        {
          float rpm_fw = 0.0f;
          memcpy(&rpm_fw, &s->rx[3], sizeof(rpm_fw));
          if (rpm_fw > -1.0e6f && rpm_fw < 1.0e6f) s->rpm = rpm_fw;
        }
        s->prev_raw_angle = new_raw_angle;
        s->prev_angle_valid = 1;
      }
      /* Consumir la trama del FIFO */
      s->rx_len -= HIL_DATA_LEN;
      if (s->rx_len > 0) {
        memmove(s->rx, s->rx + HIL_DATA_LEN, s->rx_len);
      }
      return 0;
    }
    if (i == 0) {
      int space = (int)sizeof(s->rx) - s->rx_len;
      if (space > 0) {
        if (ReadFile(s->hSerial, s->rx + s->rx_len, space, &bytesRead, NULL) && bytesRead > 0) {
          s->rx_len += (int)bytesRead;
        }
      }
    }
  }
  return -1;  /* sin trama completa disponible — guardamos lo leído */
}
#endif /* _WIN32 */
#endif /* SERIAL_WIN_H */