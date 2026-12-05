#include "ch32v20x.h"
#include <stdint.h>
#include <string.h>

#define OP_NOP          0x00
#define OP_MOV          0x01
#define OP_ADD          0x02
#define OP_SUB          0x03
#define OP_MUL_Q16      0x04
#define OP_CLAMP        0x05
#define OP_MUX          0x06
#define OP_INT_EULER    0x07
#define OP_SIN_LUT      0x08
#define OP_BOOST_STEP   0x09
#define OP_HALT         0xFF

#define CMD_LOAD        0x01
#define CMD_SET_REG     0x02
#define CMD_CTRL        0x03

#define UART_RX_BUF_SIZE 256
#define SIN_LUT_SIZE    256

#define SCALE_TO_PWM    511

volatile int32_t regs[128];
uint32_t code[256];
uint16_t code_len = 0;
uint8_t  vm_running = 0;

static uint16_t tim4_arr = 1439;
static uint8_t  dac1_reg = 0, dac2_reg = 0;
static int32_t  dac1_scale = 65536, dac2_scale = 65536;
static uint8_t  tel1_reg = 0, tel2_reg = 1;
static uint16_t telemetry_every = 1000;
static uint16_t telemetry_cnt = 0;

static uint8_t uart_rx_buf[UART_RX_BUF_SIZE];
static volatile uint16_t uart_rx_head = 0, uart_rx_tail = 0;

static int32_t boost_iL_q24 = 0;
static int32_t boost_Vout_q24 = 0;

static const int32_t sin_lut[SIN_LUT_SIZE] = {
    0, 1608, 3216, 4821, 6423, 8021, 9614, 11201, 12782, 14355, 15920, 17475,
    19020, 20553, 22074, 23581, 25074, 26551, 28012, 29455, 30880, 32287, 33674,
    35040, 36385, 37708, 39008, 40285, 41537, 42765, 43968, 45145, 46296, 47419,
    48515, 49582, 50620, 51628, 52606, 53553, 54469, 55354, 56207, 57028, 57817,
    58573, 59296, 59985, 60641, 61262, 61849, 62402, 62919, 63402, 63849, 64260,
    64636, 64975, 65278, 65544, 65774, 65967, 66123, 66242, 66324, 66369, 66377,
    66347, 66280, 66176, 66034, 65855, 65638, 65383, 65091, 64761, 64394, 63990,
    63548, 63069, 62552, 61998, 61407, 60779, 60113, 59411, 58671, 57895, 57082,
    56233, 55347, 54426, 53468, 52474, 51445, 50379, 49279, 48143, 46973, 45768,
    44529, 43256, 41950, 40611, 39240, 37837, 36402, 34937, 33441, 31916, 30361,
    28778, 27167, 25528, 23863, 22171, 20454, 18712, 16946, 15156, 13343, 11507,
    9650, 7771, 5872, 3953, 2015, 59, -1895, -3842, -5786, -7726, -9662, -11593,
    -13519, -15439, -17352, -19258, -21157, -23047, -24929, -26801, -28664, -30517,
    -32359, -34191, -36011, -37820, -39617, -41402, -43174, -44933, -46679, -48410,
    -50128, -51831, -53519, -55193, -56851, -58493, -60119, -61728, -63320, -64894,
    -66450, -67987, -69505, -71004, -72483, -73942, -75381, -76799, -78197, -79573,
    -80928, -82261, -83572, -84860, -86125, -87366, -88584, -89778, -90948, -92093,
    -93214, -94309, -95379, -96423, -97441, -98432, -99397, -100334, -101244, -102127,
    -102982, -103809, -104608, -105378, -106120, -106832, -107515, -108169, -108793, -109387,
    -109951, -110484, -110987, -111459, -111901, -112311, -112691, -113039, -113357, -113643,
    -113899, -114123, -114317, -114479, -114610, -114710, -114778, -114816, -114822, -114797,
    -114741, -114654, -114536, -114386, -114206, -113994, -113751, -113477, -113172, -112836,
    -112469, -112070, -111640, -111180, -110688, -110165, -109612, -109027, -108412, -107765,
    -107088, -106380, -105641, -104872, -104072, -103241, -102380, -101488, -100565, -99612,
    -98629, -97616, -96572, -95498, -94394, -93260, -92096, -90903, -89680, -88428,
    -87146, -85836, -84497, -83130, -81734, -80311, -78860, -77382, -75877, -74345,
    -72787, -71204, -69595, -67961, -66303, -64621, -62915, -61187, -59436, -57663,
    -55868, -54052, -52215, -50358, -48480, -46583, -44667, -42732, -40780, -38810,
    -36824, -34821, -32803, -30770, -28723, -26662, -24588, -22502, -20404, -18295,
    -16175, -14046, -11908, -9762, -7608, -5447, -3279, -1104,
    1104, 3279, 5447, 7608, 9762, 11908, 14046, 16175, 18295, 20404, 22502, 24588,
    26662, 28723, 30770, 32803, 34821, 36824, 38810, 40780, 42732, 44667, 46583, 48480,
    50358, 52215, 54052, 55868, 57663, 59436, 61187, 62915, 64621, 66303, 67961, 69595,
    71204, 72787, 74345, 75877, 77382, 78860, 80311, 81734, 83130, 84497, 85836, 87146,
    88428, 89680, 90903, 92096, 93260, 94394, 95498, 96572, 97616, 98629, 99612, 100565,
    101488, 102380, 103241, 104072, 104872, 105641, 106380, 107088, 107765, 108412, 109027, 109612,
    110165, 110688, 111180, 111640, 112070, 112469, 112836, 113172, 113477, 113751, 113994, 114206,
    114386, 114536, 114654, 114741, 114797, 114822, 114816, 114778, 114710, 114610, 114479, 114317,
    114123, 113899, 113643, 113357, 113039, 112691, 112311, 111901, 111459, 110987, 110484, 109951,
    109387, 108793, 108169, 107515, 106832, 106120, 105378, 104608, 103809, 102982, 102127, 101244,
    100334, 99397, 98432, 97441, 96423, 95379, 94309, 93214, 92093, 90948, 89778, 88584,
    87366, 86125, 84860, 83572, 82261, 80928, 79573, 78197, 76799, 75381, 73942, 72483,
    71004, 69505, 67987, 66450, 64894, 63320, 61728, 60119, 58493, 56851, 55193, 53519,
    51831, 50128, 48410, 46679, 44933, 43174, 41402, 39617, 37820, 36011, 34191, 32359,
    30517, 28664, 26801, 24929, 23047, 21157, 19258, 17352, 15439, 13519, 11593, 9662,
    7726, 5786, 3842, 1895, -59, -2015, -3953, -5872, -7771, -9650, -11507, -13343,
    -15156, -16946, -18712, -20454, -22171, -23863, -25528, -27167, -28778, -30361, -31916, -33441,
    -34937, -36402, -37837, -39240, -40611, -41950, -43256, -44529, -45768, -46973, -48143, -49279,
    -50379, -51445, -52474, -53468, -54426, -55347, -56233, -57082, -57895, -58671, -59411, -60113,
    -60779, -61407, -61998, -62552, -63069, -63548, -63990, -64394, -64761, -65091, -65383, -65638,
    -65855, -66034, -66176, -66280, -66347, -66377, -66369, -66324, -66242, -66123, -65967, -65774,
    -65544, -65278, -64975, -64636, -64260, -63849, -63402, -62919, -62402, -61849, -61262, -60641,
    -59985, -59296, -58573, -57817, -57028, -56207, -55354, -54469, -53553, -52606, -51628, -50620,
    -49582, -48515, -47419, -46296, -45145, -43968, -42765, -41537, -40285, -39008, -37708, -36385,
    -35040, -33674, -32287, -30880, -29455, -28012, -26551, -25074, -23581, -22074, -20553, -19020,
    -17475, -15920, -14355, -12782, -11201, -9614, -8021, -6423, -4821, -3216, -1608
};

static uint16_t crc16_ccitt(const uint8_t *data, uint16_t len) {
    uint16_t crc = 0xFFFF;
    for (uint16_t i = 0; i < len; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (uint8_t j = 0; j < 8; j++) {
            crc = (crc & 0x8000) ? (crc << 1) ^ 0x1021 : (crc << 1);
        }
    }
    return crc;
}

static inline void vm_execute(void) {
    uint32_t pc = 0;
    while (pc < code_len) {
        uint32_t instr = code[pc++];
        uint8_t  op  = (instr >> 24) & 0xFF;
        uint8_t  dst = (instr >> 16) & 0xFF;
        uint8_t  s1  = (instr >> 8)  & 0xFF;
        uint8_t  s2  = instr & 0xFF;

        if (op == OP_HALT) break;

        switch (op) {
            case OP_NOP: break;
            case OP_MOV: regs[dst] = regs[s1]; break;
            case OP_ADD: regs[dst] = regs[s1] + regs[s2]; break;
            case OP_SUB: regs[dst] = regs[s1] - regs[s2]; break;
            case OP_MUL_Q16:
                regs[dst] = (int32_t)(((int64_t)regs[s1] * regs[s2]) >> 16);
                break;
            case OP_CLAMP: {
                int32_t v = regs[dst];
                int32_t mn = regs[s1];
                int32_t mx = regs[s2];
                if (v < mn) v = mn;
                if (v > mx) v = mx;
                regs[dst] = v;
                break;
            }
            case OP_MUX:
                regs[dst] = (regs[2] != 0) ? regs[s1] : regs[s2];
                break;
            case OP_INT_EULER:
                regs[dst] += (int32_t)(((int64_t)regs[s1] * regs[s2]) >> 16);
                break;
            case OP_SIN_LUT: {
                uint32_t phase = (uint32_t)regs[s1] >> 8;
                regs[dst] = sin_lut[phase & 0xFF];
                break;
            }
            case OP_BOOST_STEP: {
                int32_t Vin_q16 = regs[s1];
                int32_t Ts_div_L_q16 = regs[s1 + 1];
                int32_t Ts_div_C_q16 = regs[s1 + 2];
                int32_t Ts_div_RC_q16 = regs[s1 + 3];
                int32_t gate = regs[2];

                int64_t Vin_q24 = (int64_t)Vin_q16 << 8;
                int64_t Vout_q24 = boost_Vout_q24;
                int64_t iL_q24 = boost_iL_q24;

                int64_t diL = (Vin_q24 - (gate ? Vout_q24 : 0)) * Ts_div_L_q16;
                iL_q24 += diL >> 16;
                if (iL_q24 < 0) iL_q24 = 0;

                int64_t dVout = (gate ? 0 : iL_q24) * Ts_div_C_q16 - Vout_q24 * Ts_div_RC_q16;
                Vout_q24 += dVout >> 16;

                boost_iL_q24 = (int32_t)iL_q24;
                boost_Vout_q24 = (int32_t)Vout_q24;

                regs[dst] = (int32_t)(Vout_q24 >> 8);
                regs[dst + 1] = (int32_t)(iL_q24 >> 8);
                break;
            }
        }
    }
}

void TIM4_IRQHandler(void) __attribute__((interrupt("WCH-Interrupt-fast"), section(".highcode")));
void TIM4_IRQHandler(void) {
    GPIO_SetBits(GPIOB, GPIO_Pin_0);

    regs[2] = (GPIO_ReadInputDataBit(GPIOA, GPIO_Pin_8) != 0) ? 65536 : 0;

    if (vm_running) {
        vm_execute();

        int32_t v1 = regs[dac1_reg];
        int32_t v2 = regs[dac2_reg];
        int32_t p1 = (int32_t)(((int64_t)v1 * dac1_scale) >> 16);
        int32_t p2 = (int32_t)(((int64_t)v2 * dac2_scale) >> 16);
        if (p1 < 0) p1 = 0; else if (p1 > 511) p1 = 511;
        if (p2 < 0) p2 = 0; else if (p2 > 511) p2 = 511;
        TIM_SetCompare1(TIM2, (uint16_t)p1);
        TIM_SetCompare2(TIM2, (uint16_t)p2);
    }

    if (++telemetry_cnt >= telemetry_every) {
        telemetry_cnt = 0;
        int32_t t1 = regs[tel1_reg];
        int32_t t2 = regs[tel2_reg];
        char buf[32];
        int len = sprintf(buf, "%d.%04d,%d.%04d\r\n",
            (int)(t1 >> 16), (int)(((t1 & 0xFFFF) * 10000) >> 16),
            (int)(t2 >> 16), (int)(((t2 & 0xFFFF) * 10000) >> 16));
        for (int i = 0; i < len; i++) {
            while (USART_GetFlagStatus(USART1, USART_FLAG_TXE) == RESET);
            USART_SendData(USART1, (uint8_t)buf[i]);
        }
    }

    GPIO_ResetBits(GPIOB, GPIO_Pin_0);
    TIM_ClearITPendingBit(TIM4, TIM_IT_Update);
}

void USART1_IRQHandler(void) __attribute__((interrupt("WCH-Interrupt-fast")));
void USART1_IRQHandler(void) {
    if (USART_GetITStatus(USART1, USART_IT_RXNE) != RESET) {
        uint8_t data = USART_ReceiveData(USART1);
        uint16_t next = (uart_rx_head + 1) & (UART_RX_BUF_SIZE - 1);
        if (next != uart_rx_tail) {
            uart_rx_buf[uart_rx_head] = data;
            uart_rx_head = next;
        }
    }
}

static void uart_init(void) {
    GPIO_InitTypeDef GPIO_InitStructure;
    USART_InitTypeDef USART_InitStructure;
    NVIC_InitTypeDef NVIC_InitStructure;

    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA | RCC_APB2Periph_USART1, ENABLE);

    GPIO_InitStructure.GPIO_Pin = GPIO_Pin_9;
    GPIO_InitStructure.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_InitStructure.GPIO_Mode = GPIO_Mode_AF_PP;
    GPIO_Init(GPIOA, &GPIO_InitStructure);

    GPIO_InitStructure.GPIO_Pin = GPIO_Pin_10;
    GPIO_InitStructure.GPIO_Mode = GPIO_Mode_IN_FLOATING;
    GPIO_Init(GPIOA, &GPIO_InitStructure);

    USART_InitStructure.USART_BaudRate = 460800;
    USART_InitStructure.USART_WordLength = USART_WordLength_8b;
    USART_InitStructure.USART_StopBits = USART_StopBits_1;
    USART_InitStructure.USART_Parity = USART_Parity_No;
    USART_InitStructure.USART_HardwareFlowControl = USART_HardwareFlowControl_None;
    USART_InitStructure.USART_Mode = USART_Mode_Rx | USART_Mode_Tx;
    USART_Init(USART1, &USART_InitStructure);

    USART_ITConfig(USART1, USART_IT_RXNE, ENABLE);
    USART_Cmd(USART1, ENABLE);

    NVIC_InitStructure.NVIC_IRQChannel = USART1_IRQn;
    NVIC_InitStructure.NVIC_IRQChannelPreemptionPriority = 1;
    NVIC_InitStructure.NVIC_IRQChannelSubPriority = 0;
    NVIC_InitStructure.NVIC_IRQChannelCmd = ENABLE;
    NVIC_Init(&NVIC_InitStructure);
}

static void tim4_init(void) {
    TIM_TimeBaseInitTypeDef TIM_TimeBaseStructure;
    NVIC_InitTypeDef NVIC_InitStructure;

    RCC_APB1PeriphClockCmd(RCC_APB1Periph_TIM4, ENABLE);

    TIM_TimeBaseStructure.TIM_Period = tim4_arr;
    TIM_TimeBaseStructure.TIM_Prescaler = 0;
    TIM_TimeBaseStructure.TIM_ClockDivision = TIM_CKD_DIV1;
    TIM_TimeBaseStructure.TIM_CounterMode = TIM_CounterMode_Up;
    TIM_TimeBaseInit(TIM4, &TIM_TimeBaseStructure);

    TIM_ITConfig(TIM4, TIM_IT_Update, ENABLE);
    TIM_Cmd(TIM4, ENABLE);

    NVIC_InitStructure.NVIC_IRQChannel = TIM4_IRQn;
    NVIC_InitStructure.NVIC_IRQChannelPreemptionPriority = 0;
    NVIC_InitStructure.NVIC_IRQChannelSubPriority = 0;
    NVIC_InitStructure.NVIC_IRQChannelCmd = ENABLE;
    NVIC_Init(&NVIC_InitStructure);
}

static void tim2_pwm_init(void) {
    GPIO_InitTypeDef GPIO_InitStructure;
    TIM_TimeBaseInitTypeDef TIM_TimeBaseStructure;
    TIM_OCInitTypeDef TIM_OCInitStructure;

    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA, ENABLE);
    RCC_APB1PeriphClockCmd(RCC_APB1Periph_TIM2, ENABLE);

    GPIO_InitStructure.GPIO_Pin = GPIO_Pin_0 | GPIO_Pin_1;
    GPIO_InitStructure.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_InitStructure.GPIO_Mode = GPIO_Mode_AF_PP;
    GPIO_Init(GPIOA, &GPIO_InitStructure);

    TIM_TimeBaseStructure.TIM_Period = 511;
    TIM_TimeBaseStructure.TIM_Prescaler = 0;
    TIM_TimeBaseStructure.TIM_ClockDivision = TIM_CKD_DIV1;
    TIM_TimeBaseStructure.TIM_CounterMode = TIM_CounterMode_Up;
    TIM_TimeBaseInit(TIM2, &TIM_TimeBaseStructure);

    TIM_OCInitStructure.TIM_OCMode = TIM_OCMode_PWM1;
    TIM_OCInitStructure.TIM_OutputState = TIM_OutputState_Enable;
    TIM_OCInitStructure.TIM_Pulse = 0;
    TIM_OCInitStructure.TIM_OCPolarity = TIM_OCPolarity_High;
    TIM_OC1Init(TIM2, &TIM_OCInitStructure);
    TIM_OC2Init(TIM2, &TIM_OCInitStructure);

    TIM_OC1PreloadConfig(TIM2, TIM_OCPreload_Enable);
    TIM_OC2PreloadConfig(TIM2, TIM_OCPreload_Enable);
    TIM_ARRPreloadConfig(TIM2, ENABLE);
    TIM_Cmd(TIM2, ENABLE);
}

static void gpio_init(void) {
    GPIO_InitTypeDef GPIO_InitStructure;

    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA | RCC_APB2Periph_GPIOB, ENABLE);

    GPIO_InitStructure.GPIO_Pin = GPIO_Pin_8;
    GPIO_InitStructure.GPIO_Mode = GPIO_Mode_IPD;
    GPIO_Init(GPIOA, &GPIO_InitStructure);

    GPIO_InitStructure.GPIO_Pin = GPIO_Pin_0;
    GPIO_InitStructure.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_InitStructure.GPIO_Mode = GPIO_Mode_Out_PP;
    GPIO_Init(GPIOB, &GPIO_InitStructure);
    GPIO_ResetBits(GPIOB, GPIO_Pin_0);
}

static void tim3_pwm_init(uint16_t arr, uint16_t ccr) {
    GPIO_InitTypeDef GPIO_InitStructure;
    TIM_TimeBaseInitTypeDef TIM_TimeBaseStructure;
    TIM_OCInitTypeDef TIM_OCInitStructure;

    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA, ENABLE);
    RCC_APB1PeriphClockCmd(RCC_APB1Periph_TIM3, ENABLE);

    GPIO_InitStructure.GPIO_Pin = GPIO_Pin_6;
    GPIO_InitStructure.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_InitStructure.GPIO_Mode = GPIO_Mode_AF_PP;
    GPIO_Init(GPIOA, &GPIO_InitStructure);

    TIM_TimeBaseStructure.TIM_Period = arr;
    TIM_TimeBaseStructure.TIM_Prescaler = 0;
    TIM_TimeBaseStructure.TIM_ClockDivision = TIM_CKD_DIV1;
    TIM_TimeBaseStructure.TIM_CounterMode = TIM_CounterMode_Up;
    TIM_TimeBaseInit(TIM3, &TIM_TimeBaseStructure);

    TIM_OCInitStructure.TIM_OCMode = TIM_OCMode_PWM1;
    TIM_OCInitStructure.TIM_OutputState = TIM_OutputState_Enable;
    TIM_OCInitStructure.TIM_Pulse = ccr;
    TIM_OCInitStructure.TIM_OCPolarity = TIM_OCPolarity_High;
    TIM_OC1Init(TIM3, &TIM_OCInitStructure);
    TIM_OC1PreloadConfig(TIM3, TIM_OCPreload_Enable);
    TIM_ARRPreloadConfig(TIM3, ENABLE);
    TIM_Cmd(TIM3, ENABLE);
}

static uint8_t uart_read_byte(uint8_t *out) {
    if (uart_rx_head == uart_rx_tail) return 0;
    *out = uart_rx_buf[uart_rx_tail];
    uart_rx_tail = (uart_rx_tail + 1) & (UART_RX_BUF_SIZE - 1);
    return 1;
}

static void process_uart(void) {
    static enum { WAIT_HDR1, WAIT_HDR2, WAIT_CMD, WAIT_LEN, WAIT_DATA } state = WAIT_HDR1;
    static uint8_t cmd = 0;
    static uint16_t expected = 0, received = 0;
    static uint8_t data_buf[512];

    uint8_t byte;
    while (uart_read_byte(&byte)) {
        switch (state) {
            case WAIT_HDR1:
                if (byte == 0xAA) state = WAIT_HDR2;
                break;
            case WAIT_HDR2:
                state = (byte == 0x55) ? WAIT_CMD : WAIT_HDR1;
                break;
            case WAIT_CMD:
                cmd = byte;
                if (cmd == CMD_LOAD) state = WAIT_LEN;
                else if (cmd == CMD_SET_REG) { expected = 5; received = 0; state = WAIT_DATA; }
                else if (cmd == CMD_CTRL) { expected = 1; received = 0; state = WAIT_DATA; }
                else state = WAIT_HDR1;
                break;
            case WAIT_LEN:
                expected = byte;
                state = WAIT_LEN | 0x80;
                break;
            case (WAIT_LEN | 0x80):
                expected |= (uint16_t)byte << 8;
                received = 0;
                state = WAIT_DATA;
                break;
            case WAIT_DATA:
                data_buf[received++] = byte;
                if (received >= expected) {
                    uint16_t crc_recv = data_buf[received - 2] | (data_buf[received - 1] << 8);
                    uint16_t crc_calc = crc16_ccitt(data_buf, received - 2);
                    if (crc_recv == crc_calc) {
                        if (cmd == CMD_LOAD) {
                            uint16_t ptr = 0;
                            uint8_t n_const = data_buf[ptr++];
                            uint8_t n_ops = data_buf[ptr++];
                            tim4_arr = data_buf[ptr++] | (data_buf[ptr++] << 8);
                            dac1_reg = data_buf[ptr++];
                            dac1_scale = *(int32_t*)(data_buf + ptr); ptr += 4;
                            dac2_reg = data_buf[ptr++];
                            dac2_scale = *(int32_t*)(data_buf + ptr); ptr += 4;
                            tel1_reg = data_buf[ptr++];
                            tel2_reg = data_buf[ptr++];

                            TIM_Cmd(TIM4, DISABLE);
                            for (uint8_t i = 0; i < n_const; i++) {
                                regs[i] = *(int32_t*)(data_buf + ptr);
                                ptr += 4;
                            }
                            code_len = n_ops;
                            for (uint8_t i = 0; i < n_ops; i++) {
                                code[i] = *(uint32_t*)(data_buf + ptr);
                                ptr += 4;
                            }
                            for (int i = n_const; i < 128; i++) {
                                regs[i] = 0;
                            }
                            boost_iL_q24 = 0;
                            boost_Vout_q24 = 0;
                            TIM4->ATRLR = tim4_arr;
                            TIM_Cmd(TIM4, ENABLE);
                        } else if (cmd == CMD_SET_REG) {
                            uint8_t idx = data_buf[0];
                            int32_t val = *(int32_t*)(data_buf + 1);
                            __disable_irq();
                            regs[idx] = val;
                            __enable_irq();
                        } else if (cmd == CMD_CTRL) {
                            uint8_t sub = data_buf[0];
                            if (sub == 0) vm_running = 0;
                            else if (sub == 1) vm_running = 1;
                            else if (sub == 2) {
                                for (int i = 0; i < 128; i++) {
                                    regs[i] = 0;
                                }
                                boost_iL_q24 = 0;
                                boost_Vout_q24 = 0;
                            } else if (sub == 3 && received >= 5) {
                                uint16_t arr = data_buf[1] | (data_buf[2] << 8);
                                uint16_t ccr = data_buf[3] | (data_buf[4] << 8);
                                tim3_pwm_init(arr, ccr);
                            }
                        }
                    }
                    state = WAIT_HDR1;
                }
                break;
        }
    }
}

int main(void) {
    NVIC_PriorityGroupConfig(NVIC_PriorityGroup_1);
    SystemCoreClockUpdate();

    gpio_init();
    uart_init();
    tim2_pwm_init();
    tim4_init();

    vm_running = 1;

    while (1) {
        process_uart();
    }
}