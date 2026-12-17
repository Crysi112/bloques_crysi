import math
import numpy as np
from . import opcodes as ops
import random
SQ3 = np.sqrt(3.0)
def _clarke(va, vb, vc):
    al = (2.0 / 3.0) * (va - 0.5 * vb - 0.5 * vc)
    be = (1.0 / 3.0) * (vb - vc) * SQ3
    return al, be
def _inv_clarke(al, be):
    return al, -0.5 * al + SQ3 / 2.0 * be, -0.5 * al - SQ3 / 2.0 * be
def _park(al, be, th):
    c, s = np.cos(th), np.sin(th)
    return al * c + be * s, -al * s + be * c
def _inv_park(d, q, th):
    c, s = np.cos(th), np.sin(th)
    return d * c - q * s, d * s + q * c
def _busqueda_bp(bp, u):
    if u <= bp[0]:
        return 0
    if u >= bp[-1]:
        return len(bp) - 2
    lo, hi = 0, len(bp) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if bp[mid] <= u:
            lo = mid
        else:
            hi = mid
    return lo
class _Ctx:
    def __init__(self, bloques, dt, metodo, max_iter, tol, w_opt, n_sig):
        self.bloques = bloques
        self.dt = dt
        self.metodo = metodo
        self.max_iter = max_iter
        self.tol = tol
        self.w_opt = w_opt
        self.sig = np.zeros(n_sig)
        self.t = 0.0
        self.est = [np.array(b.estados_iniciales, dtype=float) for b in bloques]
def _eval_estatico(b, ctx, maxdelta):
    s = ctx.sig
    w = ctx.w_opt
    op = b.op
    if op == ops.OP_GAIN:
        y = b.param[0] * s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_SUM:
        y = sum(b.param[i] * s[idx] for i, idx in enumerate(b.in_idx))
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_MUX:
        for k, j in enumerate(b.out_idx):
            y = s[b.in_idx[k]]
            o = s[j]
            nv = o + w * (y - o)
            s[j] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_DEMUX:
        for k, j in enumerate(b.out_idx):
            y = s[b.in_idx[k]]
            o = s[j]
            nv = o + w * (y - o)
            s[j] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_LUT1D:
        n = int(b.param[0])
        bx = b.param[1:1 + n]
        dy = b.param[1 + n:]
        u = s[b.in_idx[0]]
        i = _busqueda_bp(bx, u)
        f = min(max((u - bx[i]) / (bx[i + 1] - bx[i]), 0.0), 1.0)
        y = dy[i] + f * (dy[i + 1] - dy[i])
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_LUT2D:
        nx, ny = int(b.param[0]), int(b.param[1])
        bx = b.param[2:2 + nx]
        by = b.param[2 + nx:2 + nx + ny]
        z = b.param[2 + nx + ny:]
        u1, u2 = s[b.in_idx[0]], s[b.in_idx[1]]
        i = _busqueda_bp(bx, u1)
        j = _busqueda_bp(by, u2)
        fx = min(max((u1 - bx[i]) / (bx[i + 1] - bx[i]), 0.0), 1.0)
        fy = min(max((u2 - by[j]) / (by[j + 1] - by[j]), 0.0), 1.0)
        z00 = z[j * nx + i]
        z01 = z[j * nx + i + 1]
        z10 = z[(j + 1) * nx + i]
        z11 = z[(j + 1) * nx + i + 1]
        y = ((z00 * (1 - fx) + z01 * fx) * (1 - fy)
             + (z10 * (1 - fx) + z11 * fx) * fy)
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_LUT3D:
        nx, ny, nz = int(b.param[0]), int(b.param[1]), int(b.param[2])
        bx = b.param[3:3 + nx]
        by = b.param[3 + nx:3 + nx + ny]
        bz = b.param[3 + nx + ny:3 + nx + ny + nz]
        z = b.param[3 + nx + ny + nz:]
        u1, u2, u3 = s[b.in_idx[0]], s[b.in_idx[1]], s[b.in_idx[2]]
        i = _busqueda_bp(bx, u1)
        j = _busqueda_bp(by, u2)
        k = _busqueda_bp(bz, u3)
        fx = min(max((u1 - bx[i]) / (bx[i + 1] - bx[i]), 0.0), 1.0)
        fy = min(max((u2 - by[j]) / (by[j + 1] - by[j]), 0.0), 1.0)
        fz = min(max((u3 - bz[k]) / (bz[k + 1] - bz[k]), 0.0), 1.0)
        y = 0.0
        for kk in (0, 1):
            wz = 1 - fz if kk == 0 else fz
            for jj in (0, 1):
                wy = 1 - fy if jj == 0 else fy
                for ii in (0, 1):
                    wx = 1 - fx if ii == 0 else fx
                    y += (wx * wy * wz
                          * z[(k + kk) * ny * nx + (j + jj) * nx + (i + ii)])
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_LOGICO:
        opc, umb = int(b.param[0]), b.param[1]
        if opc == 6:
            r = not (s[b.in_idx[0]] > umb)
        else:
            r = s[b.in_idx[0]] > umb
            for k in range(1, b.n_in):
                v = s[b.in_idx[k]] > umb
                if opc in (0, 2):
                    r = r and v
                elif opc in (1, 3):
                    r = r or v
                elif opc == 4:
                    r = r != v
                else:
                    r = not (r != v)
            if opc in (2, 3):
                r = not r
        y = 1.0 if r else 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_RELACIONAL:
        opc, tol = int(b.param[0]), b.param[1]
        a, bb = s[b.in_idx[0]], s[b.in_idx[1]]
        if opc == 0:
            r = abs(a - bb) <= tol
        elif opc == 1:
            r = abs(a - bb) > tol
        elif opc == 2:
            r = a < bb
        elif opc == 3:
            r = a <= bb
        elif opc == 4:
            r = a > bb
        else:
            r = a >= bb
        y = 1.0 if r else 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_CLARKE:
        al, be = _clarke(s[b.in_idx[0]], s[b.in_idx[1]], s[b.in_idx[2]])
        for j, val in zip(b.out_idx, (al, be)):
            o = s[j]
            nv = o + w * (val - o)
            s[j] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_INV_CLARKE:
        va, vb, vc = _inv_clarke(s[b.in_idx[0]], s[b.in_idx[1]])
        for j, val in zip(b.out_idx, (va, vb, vc)):
            o = s[j]
            nv = o + w * (val - o)
            s[j] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_PARK:
        d, q = _park(s[b.in_idx[0]], s[b.in_idx[1]], s[b.in_idx[2]])
        for j, val in zip(b.out_idx, (d, q)):
            o = s[j]
            nv = o + w * (val - o)
            s[j] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_INV_PARK:
        al, be = _inv_park(s[b.in_idx[0]], s[b.in_idx[1]], s[b.in_idx[2]])
        for j, val in zip(b.out_idx, (al, be)):
            o = s[j]
            nv = o + w * (val - o)
            s[j] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_QD:
        va, vb, vc, ia, ib, ic, th = (s[b.in_idx[k]] for k in range(7))
        alv, bev = _clarke(va, vb, vc)
        ali, bei = _clarke(ia, ib, ic)
        d, q = _park(alv, bev, th)
        vqs, vds = q, d
        d, q = _park(ali, bei, th)
        iqs, ids = q, d
        for j, val in zip(b.out_idx, (vqs, vds, iqs, ids)):
            o = s[j]
            nv = o + w * (val - o)
            s[j] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_SATURAR:
        u = s[b.in_idx[0]]
        lo, hi = b.param[0], b.param[1]
        y = lo if u < lo else (hi if u > hi else u)
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_TRANSFORMADOR:
        a = b.param[0]
        fases = 3 if b.n_in > 3 else 1
        for k in range(fases):
            v1 = s[b.in_idx[k]]
            i2 = s[b.in_idx[fases + k]]
            for j, val in ((b.out_idx[k], a * v1),
                           (b.out_idx[fases + k], -a * i2)):
                o = s[j]
                nv = o + w * (val - o)
                s[j] = nv
                maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_MEDIDOR_POTENCIA:
        fases = (b.n_in - 2) // 2
        Pe = sum(s[b.in_idx[k]] * s[b.in_idx[fases + k]] for k in range(fases))
        if b.n_out == 3:
            v0, v1, v2 = s[b.in_idx[0]], s[b.in_idx[1]], s[b.in_idx[2]]
            i0, i1, i2 = s[b.in_idx[3]], s[b.in_idx[4]], s[b.in_idx[5]]
            vn = (v0 + v1 + v2) / 3.0
            v0p, v1p, v2p = v0 - vn, v1 - vn, v2 - vn
            inn = (i0 + i1 + i2) / 3.0
            i0p, i1p, i2p = i0 - inn, i1 - inn, i2 - inn
            SQRT23 = 0.8164965809277260
            INV_SQRT2 = 0.7071067811865475
            va = SQRT23 * (v0p - 0.5 * v1p - 0.5 * v2p)
            vb = INV_SQRT2 * (v1p - v2p)
            ia = SQRT23 * (i0p - 0.5 * i1p - 0.5 * i2p)
            ib = INV_SQRT2 * (i1p - i2p)
            Qe = vb * ia - va * ib
        else:
            Qe = 0.0
        te = s[b.in_idx[2 * fases]] if b.in_idx[2 * fases] >= 0 else 0.0
        wm = s[b.in_idx[2 * fases + 1]] if b.in_idx[2 * fases + 1] >= 0 else 0.0
        Pm = te * wm
        vals = [Pe, Qe] if b.n_out == 3 else [Pe]
        vals.append(Pm)
        for j, val in zip(b.out_idx, vals):
            o = s[j]
            nv = o + w * (val - o)
            s[j] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_INTERRUPTOR:
        g = s[b.in_idx[0]] if b.n_in == 3 else 0.0
        va, vc = s[b.in_idx[1]], s[b.in_idx[2]]
        r_on, r_off, modo = b.param[0], b.param[1], int(b.param[2])
        r = r_off
        if (modo == 0 and g > 0.5) or (modo == 1 and va - vc > 0.0):
            r = r_on
        v = va - vc
        for j, val in zip(b.out_idx, (v / r, v)):
            o = s[j]
            nv = o + w * (val - o)
            s[j] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_PUENTE_INV_3F:
        vdc = s[b.in_idx[0]]
        a, b2, c2 = s[b.in_idx[1]], s[b.in_idx[2]], s[b.in_idx[3]]
        if b.param[0] > 0.5:
            vals = (vdc * (a - 0.5 * b2 - 0.5 * c2) / 3.0,
                    vdc * (b2 - 0.5 * a - 0.5 * c2) / 3.0,
                    vdc * (c2 - 0.5 * a - 0.5 * b2) / 3.0)
        else:
            vals = (vdc * (2.0 * a - b2 - c2) / 3.0,
                    vdc * (2.0 * b2 - a - c2) / 3.0,
                    vdc * (2.0 * c2 - a - b2) / 3.0)
        for j, val in zip(b.out_idx, vals):
            o = s[j]
            nv = o + w * (val - o)
            s[j] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_PUENTE_INV_1F:
        vdc = s[b.in_idx[0]]
        a, b2 = s[b.in_idx[1]], s[b.in_idx[2]]
        y = vdc * (a - b2) / 2.0 if b.param[0] > 0.5 else vdc * (a - b2)
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_PANEL_SOLAR:
        G, T, V = s[b.in_idx[0]], s[b.in_idx[1]], s[b.in_idx[2]]
        Ns, Np, Voc, Isc, ki = b.param[0], b.param[1], b.param[2], \
            b.param[3], b.param[6]
        Rs, Rsh, n = b.param[7], b.param[8], b.param[9]
        k_voc = b.param[10] if len(b.param) > 10 else 0.0
        Vt = 0.02585 * (T + 273.15) / 298.15
        a = Ns * n * Vt
        Iph = Np * (Isc + ki * (T - 25.0)) * (G / 1000.0)
        Voc_T = Voc * (1.0 + k_voc * (T - 25.0))
        I0 = (Iph - Voc_T / Rsh) / (np.exp(Voc_T / a) - 1.0)
        I = Iph - V / Rsh
        for _ in range(10):
            u = (V + I * Rs) / a
            if u > 700.0:
                u = 700.0
            e = np.exp(u)
            g = Iph - I0 * (e - 1.0) - (V + I * Rs) / Rsh - I
            gp = -I0 * (Rs / a) * e - Rs / Rsh - 1.0
            dI = g / gp
            lam, g1 = 1.0, abs(g)
            for _ in range(4):
                In = I - lam * dI
                u2 = (V + In * Rs) / a
                if u2 > 700.0:
                    u2 = 700.0
                g2 = abs(Iph - I0 * (np.exp(u2) - 1.0)
                         - (V + In * Rs) / Rsh - In)
                if g2 <= g1 or lam <= 0.125:
                    break
                lam *= 0.5
            I -= lam * dI
        o = s[b.out_idx[0]]
        nv = o + w * (I - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_PWM_1F:
        fsw, td_frac_param = b.param
        td_frac = td_frac_param * fsw
        d = s[b.in_idx[0]]
        d_eff = max(0.0, min(1.0, d - td_frac))
        phi = (ctx.t * fsw) % 1.0
        car = 2.0 * phi if phi < 0.5 else 2.0 * (1.0 - phi)
        val = 1.0 if car < d_eff else 0.0
        o = s[b.out_idx[0]]
        s[b.out_idx[0]] = val
        maxdelta[0] = max(maxdelta[0], abs(val - o))
    elif op == ops.OP_PWM_SPWM:
        f_out, fsw, fase, td_frac_param = b.param
        td_frac = td_frac_param * fsw
        mod = max(0.0, min(1.0, s[b.in_idx[0]]))
        omega = 2.0 * np.pi * f_out * ctx.t
        phi = (ctx.t * fsw) % 1.0
        car = 2.0 * phi if phi < 0.5 else 2.0 * (1.0 - phi)
        TWO_PI_3 = 2.0 * np.pi / 3.0
        for k in range(3):
            ref = 0.5 + 0.5 * mod * np.sin(omega - k * TWO_PI_3 + fase)
            d_eff = max(0.0, min(1.0, ref - td_frac))
            val = 1.0 if car < d_eff else 0.0
            o = s[b.out_idx[k]]
            s[b.out_idx[k]] = val
            maxdelta[0] = max(maxdelta[0], abs(val - o))
    elif op == ops.OP_PWM_SVPWM:
        Vdc, fsw, td_frac_param = b.param
        td_frac = td_frac_param * fsw
        Va, Vb = s[b.in_idx[0]], s[b.in_idx[1]]
        Vmax = Vdc / SQ3
        Vmag = np.sqrt(Va*Va + Vb*Vb)
        scale = min(Vmag, Vmax) / Vmag if Vmag > 1e-12 else 0.0
        Vn_a = Va * scale / Vmax
        Vn_b = Vb * scale / Vmax
        theta = np.arctan2(Vn_b, Vn_a)
        if theta < 0.0:
            theta += 2.0 * np.pi
        sector = int(theta / (np.pi / 3.0)) + 1
        sector = min(sector, 6)
        theta_s = theta - (sector - 1) * (np.pi / 3.0)
        mag = np.sqrt(Vn_a*Vn_a + Vn_b*Vn_b)
        T1 = mag * np.sin(np.pi / 3.0 - theta_s)
        T2 = mag * np.sin(theta_s)
        T0 = max(0.0, 1.0 - T1 - T2)
        h = T0 * 0.5
        if sector == 1:
            da, db, dc = T1 + T2 + h, T2 + h, h
        elif sector == 2:
            da, db, dc = T1 + h, T1 + T2 + h, h
        elif sector == 3:
            da, db, dc = h, T1 + T2 + h, T2 + h
        elif sector == 4:
            da, db, dc = h, T1 + h, T1 + T2 + h
        elif sector == 5:
            da, db, dc = T2 + h, h, T1 + T2 + h
        else:
            da, db, dc = T1 + T2 + h, h, T1 + h
        da = max(0.0, da - td_frac)
        db = max(0.0, db - td_frac)
        dc = max(0.0, dc - td_frac)
        phi = (ctx.t * fsw) % 1.0
        car = 2.0 * phi if phi < 0.5 else 2.0 * (1.0 - phi)
        vals = [1.0 if car < da else 0.0,
                1.0 if car < db else 0.0,
                1.0 if car < dc else 0.0]
        for k, val in enumerate(vals):
            o = s[b.out_idx[k]]
            s[b.out_idx[k]] = val
            maxdelta[0] = max(maxdelta[0], abs(val - o))
    elif b.op == ops.OP_RES_TERMICA:
        y = (s[b.in_idx[0]] - s[b.in_idx[1]]) / b.param[0]
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif b.op == ops.OP_ENGRANAJE:
        a = b.param[0]
        for k, j in enumerate(b.out_idx):
            y = a * s[b.in_idx[0]] if k == 0 else s[b.in_idx[1]] / a
            o = s[j]
            nv = o + w * (y - o)
            s[j] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif b.op == ops.OP_EMBRAGUE:
        Tmax, umb = b.param[0], b.param[1]
        T = s[b.in_idx[0]]
        if s[b.in_idx[1]] > umb:
            y = max(min(T, Tmax), -Tmax)
        else:
            y = 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif b.op == ops.OP_FALLO_PROG:
        t_fallo, valor, modo = b.param[0], b.param[1], b.param[2]
        u = s[b.in_idx[0]]
        y = (u + valor if modo > 0.5 else valor) if ctx.t >= t_fallo else u
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif b.op == ops.OP_FALLO_EVENTO:
        umb, valor, modo = b.param[0], b.param[1], b.param[2]
        u = s[b.in_idx[0]]
        y = (u + valor if modo > 0.5 else valor) if s[b.in_idx[1]] > umb else u
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif b.op == ops.OP_MULTIPLICADOR:
        y = s[b.in_idx[0]] * s[b.in_idx[1]]
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif b.op == ops.OP_RESISTENCIA:
        y = s[b.in_idx[0]] / b.param[0]
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif b.op == ops.OP_SAT_VECTORIAL:
        Vmax = b.param[0]
        vd = s[b.in_idx[0]]
        vq = s[b.in_idx[1]]
        mag = np.sqrt(vd * vd + vq * vq)
        scale = 1.0
        if mag > Vmax and mag > 1e-12:
            scale = Vmax / mag
        for k, val in enumerate([vd * scale, vq * scale]):
            o = s[b.out_idx[k]]
            nv = o + w * (val - o)
            s[b.out_idx[k]] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_CARGA_PQ_3F:
        va, vb, vc = s[b.in_idx[0]], s[b.in_idx[1]], s[b.in_idx[2]]
        vn = (va + vb + vc) / 3.0
        v0, v1, v2 = va - vn, vb - vn, vc - vn
        SQRT23 = 0.8164965809277260
        INV_SQRT2 = 0.7071067811865475
        INV_SQRT6 = 0.4082482904638630
        valpha = SQRT23 * (v0 - 0.5 * v1 - 0.5 * v2)
        vbeta = INV_SQRT2 * (v1 - v2)
        vmag2 = valpha * valpha + vbeta * vbeta
        if vmag2 < 1e-6:
            ia, ib, ic = 0.0, 0.0, 0.0
        else:
            P_total = b.param[0]
            Q_total = b.param[1]
            ialpha = (P_total * valpha + Q_total * vbeta) / vmag2
            ibeta  = (P_total * vbeta - Q_total * valpha) / vmag2
            ia = SQRT23 * ialpha
            ib = -INV_SQRT6 * ialpha + INV_SQRT2 * ibeta
            ic = -INV_SQRT6 * ialpha - INV_SQRT2 * ibeta
        for k, val in enumerate((ia, ib, ic)):
            o = s[b.out_idx[k]]
            nv = o + w * (val - o)
            s[b.out_idx[k]] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif b.op == ops.OP_CALCULO_IDC:
        vd = s[b.in_idx[0]]
        vq = s[b.in_idx[1]]
        id_ = s[b.in_idx[2]]
        iq = s[b.in_idx[3]]
        vdc = s[b.in_idx[4]]
        eff = b.param[0] if len(b.param) >= 1 else 1.0
        idc = 0.0
        if vdc > 1e-3:
            idc = 1.5 * (vd * id_ + vq * iq) / (vdc * eff)
        o = s[b.out_idx[0]]
        nv = o + w * (idc - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif b.op == ops.OP_VCVS:
        vp, vn = s[b.in_idx[0]], s[b.in_idx[1]]
        gain = b.param[0] if b.param else 1.0
        y = gain * (vp - vn)
        o = s[b.out_idx[0]]
        s[b.out_idx[0]] = o + w * (y - o)
        maxdelta[0] = max(maxdelta[0], abs(s[b.out_idx[0]] - o))
    elif b.op == ops.OP_VCCS:
        vp, vn = s[b.in_idx[0]], s[b.in_idx[1]]
        gm = b.param[0] if b.param else 1.0
        y = gm * (vp - vn)
        o = s[b.out_idx[0]]
        s[b.out_idx[0]] = o + w * (y - o)
        maxdelta[0] = max(maxdelta[0], abs(s[b.out_idx[0]] - o))
    # --- New Source blocks ---
    elif op == ops.OP_CLOCK:
        decimation = int(b.param[0]) if b.param else 1
        if decimation <= 0:
            decimation = 1
        y = ctx.t if (int(ctx.t / ctx.dt) % decimation == 0) else 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_DIGITAL_CLOCK:
        y = ctx.t
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_CHIRP:
        f0, t1, f1, method = b.param[0], b.param[1], b.param[2], b.param[3]
        t = ctx.t
        if method == 0:  # linear
            f_inst = f0 + (f1 - f0) * t / t1 if t1 > 0 else f0
            phase = 2 * np.pi * (f0 * t + 0.5 * (f1 - f0) * t * t / t1)
        elif method == 1:  # logarithmic
            if f0 > 0 and f1 > 0 and t1 > 0:
                beta = np.log(f1 / f0) / t1
                f_inst = f0 * np.exp(beta * t)
                phase = 2 * np.pi * f0 * (np.exp(beta * t) - 1) / beta if beta != 0 else 2 * np.pi * f0 * t
            else:
                f_inst = f0
                phase = 2 * np.pi * f0 * t
        else:  # quadratic
            if t1 > 0:
                beta = (f1 - f0) / (t1 * t1)
                f_inst = f0 + beta * t * t
                phase = 2 * np.pi * (f0 * t + beta * t * t * t / 3)
            else:
                f_inst = f0
                phase = 2 * np.pi * f0 * t
        y = np.sin(phase)
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_RANDOM_NUMBER:
        mean, variance, seed = b.param[0], b.param[1], int(b.param[2])
        r = ((seed * 1103515245 + 12345) % 2147483648) / 2147483648.0
        y = mean + np.sqrt(variance) * (2 * r - 1) * np.sqrt(12)
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_UNIFORM_RANDOM:
        minimum, maximum, seed = b.param[0], b.param[1], int(b.param[2])
        r = ((seed * 1103515245 + 12345) % 2147483648) / 2147483648.0
        y = minimum + r * (maximum - minimum)
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_COUNTER_FREE:
        num_bits = int(b.param[0])
        max_val = 2 ** num_bits
        y = s[b.out_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_COUNTER_LIMITED:
        upper_limit = int(b.param[0])
        y = s[b.out_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_SIGNAL_GENERATOR:
        wave_form, amplitude, frequency, samples_per_period = b.param[0], b.param[1], b.param[2], b.param[3]
        t = ctx.t
        omega = 2 * np.pi * frequency * t
        if wave_form == 0:
            y = amplitude * np.sin(omega)
        elif wave_form == 1:
            y = amplitude * (1.0 if np.sin(omega) >= 0 else -1.0)
        elif wave_form == 2:
            y = amplitude * (2.0 * (omega / (2 * np.pi) - np.floor(0.5 + omega / (2 * np.pi))))
        else:
            y = amplitude * (2 * random.random() - 1.0)
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_WAVEFORM_GENERATOR:
        output_signal, amplitude, frequency = b.param[0], b.param[1], b.param[2]
        t = ctx.t
        omega = 2 * np.pi * frequency * t
        if output_signal == 0:
            y = amplitude * np.sin(omega)
        elif output_signal == 1:
            y = amplitude * (1.0 if np.sin(omega) >= 0 else -1.0)
        elif output_signal == 2:
            y = amplitude * (2.0 * (omega / (2 * np.pi) - np.floor(0.5 + omega / (2 * np.pi))))
        else:
            y = amplitude * np.sin(omega)
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_REPEATING_SEQUENCE:
        n = int(b.param[0])
        tt = b.param[1:1+n]
        yy = b.param[1+n:1+2*n]
        t = ctx.t
        if t <= tt[0]:
            y = yy[0]
        elif t >= tt[-1]:
            y = yy[-1]
        else:
            i = _busqueda_bp(tt, t)
            f = (t - tt[i]) / (tt[i+1] - tt[i])
            y = yy[i] + f * (yy[i+1] - yy[i])
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_REPEATING_SEQ_INTERP:
        n = int(b.param[0])
        method = int(b.param[1])
        tt = b.param[2:2+n]
        yy = b.param[2+n:2+2*n]
        t = ctx.t
        if t <= tt[0]:
            y = yy[0]
        elif t >= tt[-1]:
            y = yy[-1]
        else:
            i = _busqueda_bp(tt, t)
            f = (t - tt[i]) / (tt[i+1] - tt[i])
            y = yy[i] + f * (yy[i+1] - yy[i])
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_REPEATING_SEQ_STAIR:
        n = int(b.param[0])
        tt = b.param[1:1+n]
        yy = b.param[1+n:1+2*n]
        t = ctx.t
        if t <= tt[0]:
            y = yy[0]
        elif t >= tt[-1]:
            y = yy[-1]
        else:
            i = _busqueda_bp(tt, t)
            y = yy[i]
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_GROUND:
        y = 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_ENUM_CONSTANT:
        y = b.param[0]
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    # --- New Discontinuities ---
    elif op == ops.OP_DEAD_ZONE:
        u = s[b.in_idx[0]]
        lo, hi = b.param[0], b.param[1]
        if u < lo:
            y = u - lo
        elif u > hi:
            y = u - hi
        else:
            y = 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_DEAD_ZONE_DYNAMIC:
        u = s[b.in_idx[0]]
        lo = s[b.in_idx[1]]
        hi = s[b.in_idx[2]]
        if u < lo:
            y = u - lo
        elif u > hi:
            y = u - hi
        else:
            y = 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_BACKLASH:
        u = s[b.in_idx[0]]
        deadband = b.param[0]
        y = s[b.out_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_COULOMB_FRICTION:
        u = s[b.in_idx[0]]
        coulomb, viscous, offset = b.param[0], b.param[1], b.param[2]
        if u > 0:
            y = coulomb + viscous * u + offset
        elif u < 0:
            y = -coulomb + viscous * u + offset
        else:
            y = 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_QUANTIZER:
        u = s[b.in_idx[0]]
        q = b.param[0]
        y = q * np.round(u / q)
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_RATE_LIMITER_DYNAMIC:
        u = s[b.in_idx[0]]
        up = s[b.in_idx[1]]
        lo = s[b.in_idx[2]]
        y = s[b.out_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_PWM_BLOCK:
        fsw, amplitude = b.param[0], b.param[1]
        d = s[b.in_idx[0]]
        phi = (ctx.t * fsw) % 1.0
        car = 2.0 * phi if phi < 0.5 else 2.0 * (1.0 - phi)
        y = amplitude if car < d else 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_VAR_PULSE_GENERATOR:
        fsw, amplitude = b.param[0], b.param[1]
        d = s[b.in_idx[0]]
        phi = (ctx.t * fsw) % 1.0
        car = 2.0 * phi if phi < 0.5 else 2.0 * (1.0 - phi)
        y = amplitude if car < d else 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_WRAP_TO_ZERO:
        u = s[b.in_idx[0]]
        threshold, wrapped = b.param[0], b.param[1]
        y = wrapped if u > threshold else u
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_HIT_CROSSING:
        u = s[b.in_idx[0]]
        offset, direction, show_output = b.param[0], b.param[1], b.param[2]
        y = 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    # --- New Logic blocks ---
    elif op == ops.OP_BITWISE:
        operator, bit_mask, use_bit_mask, treat_as_single = b.param[0], b.param[1], b.param[2], b.param[3]
        if operator == 5:
            u = s[b.in_idx[0]]
            y = float(~int(u))
        else:
            r = float(int(s[b.in_idx[0]]) & int(bit_mask) if use_bit_mask else int(s[b.in_idx[0]]))
            for k in range(1, b.n_in):
                v = float(int(s[b.in_idx[k]]) & int(bit_mask) if use_bit_mask else int(s[b.in_idx[k]]))
                if operator == 0:
                    r = r & v
                elif operator == 1:
                    r = r | v
                elif operator == 2:
                    r = ~(r | v)
                elif operator == 3:
                    r = ~(r & v)
                elif operator == 4:
                    r = r ^ v
            y = r
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_BIT_CLEAR:
        u = int(s[b.in_idx[0]])
        bit = int(b.param[0])
        y = float(u & ~(1 << bit))
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_BIT_SET:
        u = int(s[b.in_idx[0]])
        bit = int(b.param[0])
        y = float(u | (1 << bit))
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_BIT_TO_INTEGER:
        u = s[b.in_idx[0]]
        y = float(int(u))
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_INTEGER_TO_BIT:
        u = int(s[b.in_idx[0]])
        bits = b.n_out
        for k in range(bits):
            bit_val = 1.0 if (u >> k) & 1 else 0.0
            o = s[b.out_idx[k]]
            nv = o + w * (bit_val - o)
            s[b.out_idx[k]] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_EXTRACT_BITS:
        u = int(s[b.in_idx[0]])
        mode, start, end = b.param[0], int(b.param[1]), int(b.param[2])
        if mode == 0:
            bits = u.bit_length()
            start = bits // 2
            end = bits - 1
        elif mode == 1:
            bits = u.bit_length()
            start = 0
            end = bits // 2 - 1
        mask = ((1 << (end - start + 1)) - 1) << start
        y = float((u & mask) >> start)
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_SHIFT_ARITHMETIC:
        u = int(s[b.in_idx[0]])
        shift = int(b.param[0])
        bp = int(b.param[1])
        if shift >= 0:
            y = float(u << shift)
        else:
            y = float(u >> (-shift))
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_COMBINATORIAL_LOGIC:
        n_in = int(b.param[0])
        n_rows = int(b.param[1])
        truth = b.param[2:]
        inputs = [int(s[b.in_idx[k]] > 0.5) for k in range(n_in)]
        y = 0.0
        for row in range(n_rows):
            match = True
            for k in range(n_in):
                if int(truth[row * (n_in + 1) + k]) != inputs[k]:
                    match = False
                    break
            if match:
                y = float(truth[row * (n_in + 1) + n_in])
                break
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_COMPARE_TO_CONSTANT:
        u = s[b.in_idx[0]]
        operator, constant, tol = int(b.param[0]), b.param[1], b.param[2]
        if operator == 0:
            r = abs(u - constant) <= tol
        elif operator == 1:
            r = abs(u - constant) > tol
        elif operator == 2:
            r = u < constant
        elif operator == 3:
            r = u <= constant
        elif operator == 4:
            r = u > constant
        else:
            r = u >= constant
        y = 1.0 if r else 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_COMPARE_TO_ZERO:
        u = s[b.in_idx[0]]
        operator, tol = int(b.param[0]), b.param[1]
        if operator == 0:
            r = abs(u) <= tol
        elif operator == 1:
            r = abs(u) > tol
        elif operator == 2:
            r = u < 0
        elif operator == 3:
            r = u <= 0
        elif operator == 4:
            r = u > 0
        else:
            r = u >= 0
        y = 1.0 if r else 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    # --- New Signal Routing ---
    elif op == ops.OP_SWITCH:
        criteria, threshold = int(b.param[0]), b.param[1]
        u1 = s[b.in_idx[0]]
        ctrl = s[b.in_idx[1]]
        u2 = s[b.in_idx[2]]
        if criteria == 0:
            cond = ctrl >= threshold
        elif criteria == 1:
            cond = ctrl > threshold
        else:
            cond = ctrl != 0
        y = u1 if cond else u2
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_MULTIPORT_SWITCH:
        num_data = int(b.param[0])
        order = int(b.param[1])
        ctrl = int(s[b.in_idx[0]]) + (0 if order == 0 else -1)
        if 0 <= ctrl < num_data:
            y = s[b.in_idx[1 + ctrl]]
        else:
            y = 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_MERGE:
        y = 0.0
        for k in range(b.n_in):
            val = s[b.in_idx[k]]
            if abs(val) > 1e-12:
                y = val
                break
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_SELECTOR:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_INDEX_VECTOR:
        ctrl = int(s[b.in_idx[0]])
        if 0 <= ctrl < b.n_in - 1:
            y = s[b.in_idx[1 + ctrl]]
        else:
            y = 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_MANUAL_SWITCH:
        u1 = s[b.in_idx[0]]
        u2 = s[b.in_idx[1]]
        y = u1
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_GOTO:
        pass
    elif op == ops.OP_FROM:
        pass
    elif op == ops.OP_GOTO_TAG_VISIBILITY:
        pass
    elif op == ops.OP_BUS_CREATOR:
        for k in range(b.n_in):
            y = s[b.in_idx[k]]
            o = s[b.out_idx[k]]
            nv = o + w * (y - o)
            s[b.out_idx[k]] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_BUS_SELECTOR:
        for k in range(b.n_out):
            y = s[b.in_idx[0]]
            o = s[b.out_idx[k]]
            nv = o + w * (y - o)
            s[b.out_idx[k]] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_BUS_ASSIGNMENT:
        for k in range(b.n_out):
            y = s[b.in_idx[k]]
            o = s[b.out_idx[k]]
            nv = o + w * (y - o)
            s[b.out_idx[k]] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_DATA_STORE_MEMORY:
        pass
    elif op == ops.OP_DATA_STORE_READ:
        pass
    elif op == ops.OP_DATA_STORE_WRITE:
        pass
    elif op == ops.OP_STATE_READER:
        pass
    elif op == ops.OP_STATE_WRITER:
        pass
    elif op == ops.OP_PARAMETER_WRITER:
        pass
    elif op == ops.OP_VECTOR_CONCATENATE:
        for k in range(b.n_in):
            y = s[b.in_idx[k]]
            o = s[b.out_idx[k]]
            nv = o + w * (y - o)
            s[b.out_idx[k]] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_MATRIX_CONCATENATE:
        for k in range(b.n_in):
            y = s[b.in_idx[k]]
            o = s[b.out_idx[k]]
            nv = o + w * (y - o)
            s[b.out_idx[k]] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_VARIANT_SOURCE:
        if b.n_out > 0:
            y = s[b.in_idx[0]] if b.n_in > 0 else 0.0
            o = s[b.out_idx[0]]
            nv = o + w * (y - o)
            s[b.out_idx[0]] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_VARIANT_SINK:
        pass
    # --- New Sinks ---
    elif op == ops.OP_TO_WORKSPACE:
        pass
    elif op == ops.OP_TO_FILE:
        pass
    elif op == ops.OP_OUTPORT:
        pass
    elif op == ops.OP_TERMINATOR:
        pass
    elif op == ops.OP_STOP_SIMULATION:
        pass
    elif op == ops.OP_RECORD:
        pass
    # --- New Matrix Operations ---
    elif op == ops.OP_TRANSPOSE:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_MATRIX_MULTIPLY:
        u1 = s[b.in_idx[0]]
        u2 = s[b.in_idx[1]]
        mult_type = int(b.param[0])
        y = u1 * u2
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_CROSS_PRODUCT:
        y = 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_HERMITIAN_TRANSPOSE:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_IDENTITY_MATRIX:
        size = int(b.param[0])
        for k in range(size * size):
            val = 1.0 if (k % (size + 1)) == 0 else 0.0
            o = s[b.out_idx[k]]
            nv = o + w * (val - o)
            s[b.out_idx[k]] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_MATRIX_SUM:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    # --- New Signal Attributes ---
    elif op == ops.OP_DATA_TYPE_CONVERSION:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_DATA_TYPE_CONVERSION_INHERITED:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_DATA_TYPE_DUPLICATE:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_DATA_TYPE_PROPAGATION:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_DATA_TYPE_SCALING_STRIP:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_RATE_TRANSITION:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_SIGNAL_CONVERSION:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_SIGNAL_SPECIFICATION:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_UNIT_CONVERSION:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_WIDTH:
        y = 1.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_PROBE:
        u = s[b.in_idx[0]]
        for k in range(b.n_out):
            o = s[b.out_idx[k]]
            nv = o + w * (1.0 - o)
            s[b.out_idx[k]] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_WEIGHTED_SAMPLE_TIME:
        op_type, weight = int(b.param[0]), b.param[1]
        if op_type == 0:
            y = ctx.dt * weight
        elif op_type == 1:
            y = weight / ctx.dt if ctx.dt > 0 else 0.0
        else:
            y = ctx.dt * weight
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    # --- Model Verification ---
    elif op == ops.OP_ASSERTION:
        u = s[b.in_idx[0]]
        pass
    elif op == ops.OP_CHECK_STATIC_RANGE:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (1.0 - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_CHECK_DYNAMIC_RANGE:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (1.0 - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_CHECK_DISCRETE_GRADIENT:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (1.0 - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_CHECK_INPUT_RESOLUTION:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (1.0 - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_CHECK_STATIC_GAP:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (1.0 - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_CHECK_DYNAMIC_GAP:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (1.0 - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_CHECK_STATIC_BOUND:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (1.0 - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_CHECK_DYNAMIC_BOUND:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (1.0 - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    # --- Model-Wide Utilities ---
    elif op == ops.OP_MODEL_INFO:
        pass
    elif op == ops.OP_DOCBLOCK:
        pass
    elif op == ops.OP_BLOCK_SUPPORT_TABLE:
        pass
    # --- DateTime ---
    elif op == ops.OP_DATETIME_CLOCK:
        y = ctx.t
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_DATETIME_CONVERTER:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    # --- String ---
    elif op == ops.OP_STRING_CONSTANT:
        y = 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_STRING_TO_ASCII:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_ASCII_TO_STRING:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_COMPOSE_STRING:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_SCAN_STRING:
        u = s[b.in_idx[0]]
        for k in range(b.n_out):
            o = s[b.out_idx[k]]
            nv = o + w * (u - o)
            s[b.out_idx[k]] = nv
            maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_STRING_COMPARE:
        y = 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_STRING_CONCATENATE:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_STRING_FIND:
        y = 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_STRING_LENGTH:
        y = 0.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_STRING_TO_DOUBLE:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_STRING_TO_SINGLE:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_STRING_TO_ENUM:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_SUBSTRING:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_TO_STRING:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    # --- Dashboard ---
    elif op == ops.OP_KNOB:
        pass
    elif op == ops.OP_SLIDER:
        pass
    elif op == ops.OP_GAUGE:
        pass
    elif op == ops.OP_LAMP:
        pass
    elif op == ops.OP_DASHBOARD_DISPLAY:
        pass
    elif op == ops.OP_BUTTON:
        pass
    elif op == ops.OP_CALLBACK_BUTTON:
        pass
    elif op == ops.OP_CIRCULAR_GAUGE:
        pass
    # --- Additional Math ---
    elif op == ops.OP_INCREMENT_STORED_INTEGER:
        u = s[b.in_idx[0]]
        y = u + 1.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_DECREMENT_STORED_INTEGER:
        u = s[b.in_idx[0]]
        y = u - 1.0
        o = s[b.out_idx[0]]
        nv = o + w * (y - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_TRANSFER_FCN_DIRECT_FORM_II:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
    elif op == ops.OP_TRANSFER_FCN_DIRECT_FORM_II_T:
        u = s[b.in_idx[0]]
        o = s[b.out_idx[0]]
        nv = o + w * (u - o)
        s[b.out_idx[0]] = nv
        maxdelta[0] = max(maxdelta[0], abs(nv - o))
def _fuentes(bloques, ctx):
    s, t = ctx.sig, ctx.t
    for b in bloques:
        op = b.op
        if op == ops.OP_SRC_CONST:
            s[b.out_idx[0]] = b.param[0]
        elif op == ops.OP_SRC_STEP:
            vf, ts, v0 = b.param
            s[b.out_idx[0]] = vf if t >= ts else v0
        elif op == ops.OP_SRC_RAMP:
            k, t0, off = b.param
            s[b.out_idx[0]] = off + k * (t - t0) if t >= t0 else off
        elif op == ops.OP_SRC_SIN:
            Am, f, ph, off = b.param
            s[b.out_idx[0]] = off + Am * np.sin(2 * np.pi * f * t + ph)
        elif op == ops.OP_SRC_TRIF:
            Am, f, ph = b.param[0], b.param[1], b.param[2]
            t_ramp = b.param[3] if len(b.param) > 3 else 0.0
            suave = len(b.param) > 4 and b.param[4] > 0.5
            ramp = 1.0
            if t_ramp > 0.0 and t < t_ramp:
                u = t / t_ramp
                ramp = u * u * u * (u * (6.0 * u - 15.0) + 10.0) if suave else u
            w = 2 * np.pi * f * t
            s[b.out_idx[0]] = ramp * Am * np.sin(w + ph)
            s[b.out_idx[1]] = ramp * Am * np.sin(w + ph - 2 * np.pi / 3)
            s[b.out_idx[2]] = ramp * Am * np.sin(w + ph + 2 * np.pi / 3)
        elif op == ops.OP_PULSO_RECT:
            amp, T, duty, ph, off = b.param
            tt = (t + ph) % T
            if tt < 0.0:
                tt += T
            s[b.out_idx[0]] = off + (amp if tt < duty * T else 0.0)
        elif op == ops.OP_SRC_CSV:
            n = int(b.param[0])
            interp = b.param[1] > 0.5
            tt = b.param[2:2 + n]
            yy = b.param[2 + n:]
            if t <= tt[0]:
                y = yy[0]
            elif t >= tt[-1]:
                y = yy[-1]
            else:
                i = _busqueda_bp(tt, t)
                if interp:
                    f = (t - tt[i]) / (tt[i + 1] - tt[i])
                    y = yy[i] + f * (yy[i + 1] - yy[i])
                else:
                    y = yy[i]
            s[b.out_idx[0]] = y
        elif op == ops.OP_SRC_TABLE:
            n = int(b.param[0])
            interp = b.param[1] > 0.5
            tt = b.param[2:2 + n]
            yy = b.param[2 + n:]
            if t <= tt[0]:
                y = yy[0]
            elif t >= tt[-1]:
                y = yy[-1]
            else:
                i = _busqueda_bp(tt, t)
                if interp:
                    f = (t - tt[i]) / (tt[i + 1] - tt[i])
                    y = yy[i] + f * (yy[i + 1] - yy[i])
                else:
                    y = yy[i]
            s[b.out_idx[0]] = y
        elif op == ops.OP_CLOCK:
            decimation = int(b.param[0]) if b.param else 1
            if decimation <= 0:
                decimation = 1
            s[b.out_idx[0]] = t if (int(t / ctx.dt) % decimation == 0) else 0.0
        elif op == ops.OP_DIGITAL_CLOCK:
            s[b.out_idx[0]] = t
        elif op == ops.OP_CHIRP:
            f0, t1, f1, method = b.param[0], b.param[1], b.param[2], b.param[3]
            if method == 0:
                phase = 2 * np.pi * (f0 * t + 0.5 * (f1 - f0) * t * t / t1) if t1 > 0 else 2 * np.pi * f0 * t
            elif method == 1:
                if f0 > 0 and f1 > 0 and t1 > 0:
                    beta = np.log(f1 / f0) / t1
                    phase = 2 * np.pi * f0 * (np.exp(beta * t) - 1) / beta if beta != 0 else 2 * np.pi * f0 * t
                else:
                    phase = 2 * np.pi * f0 * t
            else:
                if t1 > 0:
                    beta = (f1 - f0) / (t1 * t1)
                    phase = 2 * np.pi * (f0 * t + beta * t * t * t / 3)
                else:
                    phase = 2 * np.pi * f0 * t
            s[b.out_idx[0]] = np.sin(phase)
        elif op == ops.OP_RANDOM_NUMBER:
            mean, variance, seed = b.param[0], b.param[1], int(b.param[2])
            r = ((seed * 1103515245 + 12345) % 2147483648) / 2147483648.0
            s[b.out_idx[0]] = mean + np.sqrt(variance) * (2 * r - 1) * np.sqrt(12)
        elif op == ops.OP_UNIFORM_RANDOM:
            minimum, maximum, seed = b.param[0], b.param[1], int(b.param[2])
            r = ((seed * 1103515245 + 12345) % 2147483648) / 2147483648.0
            s[b.out_idx[0]] = minimum + r * (maximum - minimum)
        elif op == ops.OP_COUNTER_FREE:
            num_bits = int(b.param[0])
            max_val = 2 ** num_bits
            # Updated in dynamic
            pass
        elif op == ops.OP_COUNTER_LIMITED:
            upper_limit = int(b.param[0])
            # Updated in dynamic
            pass
        elif op == ops.OP_SIGNAL_GENERATOR:
            wave_form, amplitude, frequency, samples_per_period = b.param[0], b.param[1], b.param[2], b.param[3]
            omega = 2 * np.pi * frequency * t
            if wave_form == 0:
                s[b.out_idx[0]] = amplitude * np.sin(omega)
            elif wave_form == 1:
                s[b.out_idx[0]] = amplitude * (1.0 if np.sin(omega) >= 0 else -1.0)
            elif wave_form == 2:
                s[b.out_idx[0]] = amplitude * (2.0 * (omega / (2 * np.pi) - np.floor(0.5 + omega / (2 * np.pi))))
            else:
                s[b.out_idx[0]] = amplitude * (2 * random.random() - 1.0)
        elif op == ops.OP_WAVEFORM_GENERATOR:
            output_signal, amplitude, frequency = b.param[0], b.param[1], b.param[2]
            omega = 2 * np.pi * frequency * t
            if output_signal == 0:
                s[b.out_idx[0]] = amplitude * np.sin(omega)
            elif output_signal == 1:
                s[b.out_idx[0]] = amplitude * (1.0 if np.sin(omega) >= 0 else -1.0)
            elif output_signal == 2:
                s[b.out_idx[0]] = amplitude * (2.0 * (omega / (2 * np.pi) - np.floor(0.5 + omega / (2 * np.pi))))
            else:
                s[b.out_idx[0]] = amplitude * np.sin(omega)
        elif op == ops.OP_REPEATING_SEQUENCE:
            n = int(b.param[0])
            tt = b.param[1:1+n]
            yy = b.param[1+n:1+2*n]
            if t <= tt[0]:
                s[b.out_idx[0]] = yy[0]
            elif t >= tt[-1]:
                s[b.out_idx[0]] = yy[-1]
            else:
                i = _busqueda_bp(tt, t)
                f = (t - tt[i]) / (tt[i+1] - tt[i])
                s[b.out_idx[0]] = yy[i] + f * (yy[i+1] - yy[i])
        elif op == ops.OP_REPEATING_SEQ_INTERP:
            n = int(b.param[0])
            method = int(b.param[1])
            tt = b.param[2:2+n]
            yy = b.param[2+n:2+2*n]
            if t <= tt[0]:
                s[b.out_idx[0]] = yy[0]
            elif t >= tt[-1]:
                s[b.out_idx[0]] = yy[-1]
            else:
                i = _busqueda_bp(tt, t)
                f = (t - tt[i]) / (tt[i+1] - tt[i])
                s[b.out_idx[0]] = yy[i] + f * (yy[i+1] - yy[i])
        elif op == ops.OP_REPEATING_SEQ_STAIR:
            n = int(b.param[0])
            tt = b.param[1:1+n]
            yy = b.param[1+n:1+2*n]
            if t <= tt[0]:
                s[b.out_idx[0]] = yy[0]
            elif t >= tt[-1]:
                s[b.out_idx[0]] = yy[-1]
            else:
                i = _busqueda_bp(tt, t)
                s[b.out_idx[0]] = yy[i]
        elif op == ops.OP_GROUND:
            s[b.out_idx[0]] = 0.0
        elif op == ops.OP_ENUM_CONSTANT:
            s[b.out_idx[0]] = b.param[0]
def _relay_update(b, ctx, x):
    u = ctx.sig[b.in_idx[0]]
    on, off, y_on, y_off = b.param[:4]
    y = x[0]
    if u >= on:
        y = y_on
    elif u <= off:
        y = y_off
    x[0] = y
    ctx.sig[b.out_idx[0]] = y
def _diodo_update(b, ctx, x):
    va, vc = ctx.sig[b.in_idx[0]], ctx.sig[b.in_idx[1]]
    r_on, r_off, vf, h = b.param[:4]
    v = va - vc
    on = x[0] > 0.5
    if v >= vf + h:
        on = True
    elif v <= vf - h:
        on = False
    x[0] = 1.0 if on else 0.0
    r = r_on if on else r_off
    ctx.sig[b.out_idx[0]] = v / r
    ctx.sig[b.out_idx[1]] = v
def _retenedor_update(b, ctx, x):
    umb = b.param[0]
    trig = ctx.sig[b.in_idx[1]]
    prev = x[1]
    if trig > umb and prev <= umb:
        x[0] = ctx.sig[b.in_idx[0]]
    x[1] = trig
    ctx.sig[b.out_idx[0]] = x[0]
def _maq_estados_update(b, ctx, x):
    n_trans = int(b.param[1])
    tr = b.param[2:]
    estado = int(x[0])
    for k in range(n_trans):
        from_, to, sig, opc, umb = tr[5 * k:5 * k + 5]
        if int(from_) != estado:
            continue
        u = ctx.sig[b.in_idx[int(sig)]]
        opc = int(opc)
        if opc == 0:
            ok = u < umb
        elif opc == 1:
            ok = u <= umb
        elif opc == 2:
            ok = u > umb
        elif opc == 3:
            ok = u >= umb
        elif opc == 4:
            ok = abs(u - umb) <= 1e-12
        else:
            ok = abs(u - umb) > 1e-12
        if ok:
            estado = int(to)
            break
    x[0] = estado
    ctx.sig[b.out_idx[0]] = float(estado)
def _pll_update(b, ctx, x):
    h = ctx.dt
    Kp, Ki, wff = b.param[0], b.param[1], b.param[2]
    th, xi = x[0], x[1]
    al, be = _clarke(ctx.sig[b.in_idx[0]], ctx.sig[b.in_idx[1]],
                     ctx.sig[b.in_idx[2]])
    d, q = _park(al, be, th)
    w = wff + Kp * q + Ki * xi
    x[1] = xi + h * q
    x[0] = th + h * w
    ctx.sig[b.out_idx[0]] = w
    ctx.sig[b.out_idx[1]] = x[0]
def _pmac_lut(p, ids):
    if len(p) < 9:
        return p[1] * ids + p[3], p[1]
    n = int(p[8])
    t = p[9:9 + 2 * n]
    if n < 2:
        return p[1] * ids + p[3], p[1]
    if ids <= t[0]:
        s = (t[3] - t[1]) / (t[2] - t[0])
        return t[1] + s * (ids - t[0]), s
    for k in range(n - 1):
        ia, fa, ib, fb = t[2 * k], t[2 * k + 1], t[2 * k + 2], t[2 * k + 3]
        if ids <= ib:
            s = (fb - fa) / (ib - ia)
            return fa + s * (ids - ia), s
    ia, fa = t[2 * (n - 2)], t[2 * (n - 2) + 1]
    ib, fb = t[2 * (n - 1)], t[2 * (n - 1) + 1]
    s = (fb - fa) / (ib - ia)
    return fb + s * (ids - ib), s
def _maq_deriv(b, ctx, x, dx):
    s = ctx.sig
    p = b.param
    in0 = b.in_idx
    if b.op == ops.OP_MAQ_PMAC:
        rs, Ld, Lq, lam, P, J, Bm = p[:7]
        ext = p[7] > 0.5
        iqs, ids = x[0], x[1]
        wm = s[in0[3]] if ext else x[2]
        the = (P / 2) * s[in0[4]] if ext else x[3]
        we = (P / 2) * wm
        al, be = _clarke(s[in0[0]], s[in0[1]], s[in0[2]])
        vd, vq = _park(al, be, the)
        lam_d, Lds = _pmac_lut(p, ids)
        dx[0] = (vq - rs * iqs - we * lam_d) / Lq
        dx[1] = (vd - rs * ids + we * Lq * iqs) / Lds
        Te = 1.5 * (P / 2) * (lam_d * iqs - Lq * iqs * ids)
        if not ext:
            dx[2] = (Te - s[in0[3]] - Bm * wm) / J
            dx[3] = we
    elif b.op == ops.OP_MAQ_INDUCCION:
        rs, rr, Li00, Li01, Li11, wf, P, J, Bm = p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7], p[8]
        T_f = p[9] if len(p) > 9 else 0.0
        Rc = p[10] if len(p) > 10 else 0.0
        has_Rc = Rc > 0.0
        ext = p[11] > 0.5 if len(p) > 11 else False
        lqs, lds, lqr, ldr = x[0], x[1], x[2], x[3]
        wm = s[in0[3]] if ext else x[4]
        we = (P / 2) * wm
        al, be = _clarke(s[in0[0]], s[in0[1]], s[in0[2]])
        vd, vq = _park(al, be, 0.0)
        
        if not has_Rc:
            iqs = Li00 * lqs + Li01 * lqr
            iqr = Li01 * lqs + Li11 * lqr
            ids = Li00 * lds + Li01 * ldr
            idr = Li01 * lds + Li11 * ldr
            dx[0] = vq - rs * iqs - wf * lds
            dx[1] = vd - rs * ids + wf * lqs
            dx[2] = -rr * iqr - (wf - we) * ldr
            dx[3] = -rr * idr + (wf - we) * lqr
            if not ext:
                signo = np.sign(wm)
                dx[4] = (1.5 * (P / 2) * (lds * iqs - lqs * ids) - s[in0[3]] - Bm * wm - T_f * signo) / J
                dx[5] = wm
            else:
                dx[4] = 0.0
                dx[5] = 0.0
        else:
            Lm, Lls, Llr = p[12], p[13], p[14]
            lm_q, lm_d = x[6], x[7]
            iqs = (lqs - lm_q) / Lls
            ids = (lds - lm_d) / Lls
            iqr = (lqr - lm_q) / Llr
            idr = (ldr - lm_d) / Llr
            im_qs = iqs + iqr
            im_ds = ids + idr
            dx[6] = Rc * (im_qs - lm_q / Lm)
            dx[7] = Rc * (im_ds - lm_d / Lm)
            dx[0] = vq - rs * iqs - wf * lds
            dx[1] = vd - rs * ids + wf * lqs
            dx[2] = -rr * iqr - (wf - we) * ldr
            dx[3] = -rr * idr + (wf - we) * lqr
            if not ext:
                Te = 1.5 * (P / 2) * (lds * iqs - lqs * ids)
                signo = np.sign(wm)
                dx[4] = (Te - s[in0[3]] - Bm * wm - T_f * signo) / J
                dx[5] = wm
            else:
                dx[4] = 0.0
                dx[5] = 0.0
    elif b.op == ops.OP_MAQ_SINCRONA:
        rs, rfd, rkq1, rkq2, rkd, P, J, Bm = p[:8]
        Liq = p[8:17]
        Lid = p[17:26]
        ext = len(p) > 26 and p[26] > 0.5
        lqs, lkq1, lkq2, lds, lfd, lkd = x[:6]
        wm = s[in0[4]] if ext else x[6]
        the = (P / 2) * s[in0[5]] if ext else x[7]
        wr = (P / 2) * wm
        al, be = _clarke(s[in0[0]], s[in0[1]], s[in0[2]])
        vd, vq = _park(al, be, the)
        iqs = Liq[0] * lqs + Liq[1] * lkq1 + Liq[2] * lkq2
        ikq1 = Liq[3] * lqs + Liq[4] * lkq1 + Liq[5] * lkq2
        ikq2 = Liq[6] * lqs + Liq[7] * lkq1 + Liq[8] * lkq2
        ids = Lid[0] * lds + Lid[1] * lfd + Lid[2] * lkd
        ifd = Lid[3] * lds + Lid[4] * lfd + Lid[5] * lkd
        ikd = Lid[6] * lds + Lid[7] * lfd + Lid[8] * lkd
        dx[0] = vq - rs * iqs - wr * lds
        dx[1] = -rkq1 * ikq1
        dx[2] = -rkq2 * ikq2
        dx[3] = vd - rs * ids + wr * lqs
        dx[4] = s[in0[3]] - rfd * ifd
        dx[5] = -rkd * ikd
        Te = 1.5 * (P / 2) * (lds * iqs - lqs * ids)
        if not ext:
            dx[6] = (Te - s[in0[4]] - Bm * wm) / J
            dx[7] = wr
    elif b.op == ops.OP_MAQ_CC:
        ra, La, rf, Lf, LAF, J, Bm, T_f, ext = p
        ia, i_f = x[0], x[1]
        wm = s[in0[2]] if ext else x[2]
        dx[0] = (s[in0[0]] - ra * ia - LAF * i_f * wm) / La
        dx[1] = (s[in0[1]] - rf * i_f) / Lf
        Te = LAF * i_f * ia
        if not ext:
            signo = np.sign(wm)
            dx[2] = (Te - s[in0[2]] - Bm * wm - T_f * signo) / J
            dx[3] = wm
    elif b.op == ops.OP_MAQ_DC_PM:
        ra, La, Kt, J, Bm, T_f, ext = p
        ia = x[0]
        wm = s[in0[1]] if ext else x[1]
        dx[0] = (s[in0[0]] - ra * ia - Kt * wm) / La
        Te = Kt * ia
        if not ext:
            signo = np.sign(wm)
            dx[1] = (Te - s[in0[1]] - Bm * wm - T_f * signo) / J
            dx[2] = wm
    elif b.op == ops.OP_EJE_MECANICO:
        J_eq, Bm_eq, T_f = p[0], p[1], p[2]
        wm = x[0]
        sum_Te = sum(s[in0[i]] for i in range(b.n_in - 1))
        TL = s[in0[b.n_in - 1]]
        signo = np.sign(wm)
        dx[0] = (sum_Te - TL - Bm_eq * wm - T_f * signo) / J_eq
        dx[1] = wm
    elif b.op == ops.OP_INTEGRADOR:
        du = s[in0[0]]
        if len(p) >= 2:
            if x[0] <= p[0] and du < 0.0:
                du = 0.0
            if x[0] >= p[1] and du > 0.0:
                du = 0.0
        dx[0] = du
    elif b.op == ops.OP_LIM_RAPIDEZ:
        up, down = p[0], p[1]
        pend = (s[in0[0]] - x[0]) / ctx.dt
        dx[0] = max(-down, min(up, pend))
    elif b.op in (ops.OP_POT_BUCK, ops.OP_POT_BOOST, ops.OP_POT_BUCKBOOST):
        L, C, R = p
        vin, d = s[in0[0]], s[in0[1]]
        iL, vC = x
        if b.op == ops.OP_POT_BUCK:
            dx[0] = (d * vin - vC) / L
            iC = iL
        else:
            dx[0] = (d * vin - (1 - d) * vC) / L if b.op == ops.OP_POT_BUCKBOOST \
                    else (vin - (1 - d) * vC) / L
            iC = (1 - d) * iL
        dx[1] = (iC - vC / R) / C
    elif b.op == ops.OP_POT_RECT_3F:
        C, R, Rint = p
        va, vb, vc = s[in0[0]], s[in0[1]], s[in0[2]]
        vrec = max(va, vb, vc) - min(va, vb, vc)
        ich = max((vrec - x[0]) / Rint, 0.0)
        dx[0] = (ich - x[0] / R) / C
    elif b.op == ops.OP_POT_INV_3F:
        f, fsw, m0, m1, tramp, Lf, Cf, R = p[:8]
        conmutada = int(p[8])
        vdc = s[in0[0]]
        if tramp > 0.0:
            mt = m0 + (m1 - m0) * min(ctx.t / tramp, 1.0)
        else:
            mt = m1
        mt = max(mt, 0.0)
        Tsw = 1.0 / fsw
        frac = (ctx.t % Tsw) / Tsw
        carr = -1.0 + 4.0 * frac if frac < 0.5 else 3.0 - 4.0 * frac
        for k in range(3):
            th = 2 * np.pi * f * ctx.t - (2 * np.pi / 3.0) * k
            ref = mt * np.sin(th)
            if conmutada:
                vp = 0.5 * vdc * (1.0 if ref > carr else -1.0)
            else:
                vp = 0.5 * vdc * ref
            dx[k] = (vp - x[3 + k]) / Lf
            dx[3 + k] = (x[k] - x[3 + k] / R) / Cf
    elif b.op == ops.OP_POT_INV_1F:
        f, fsw, m0, m1, tramp, Lf, Cf, R = p[:8]
        conmutada = int(p[8])
        vdc = s[in0[0]]
        if tramp > 0.0:
            mt = m0 + (m1 - m0) * min(ctx.t / tramp, 1.0)
        else:
            mt = m1
        mt = max(mt, 0.0)
        ref = mt * np.sin(2 * np.pi * f * ctx.t)
        if conmutada:
            Tsw = 1.0 / fsw
            frac = (ctx.t % Tsw) / Tsw
            carr = -1.0 + 4.0 * frac if frac < 0.5 else 3.0 - 4.0 * frac
            vp = 0.5 * vdc * (1.0 if ref > carr else -1.0)
        else:
            vp = 0.5 * vdc * ref
        dx[0] = (vp - x[1]) / Lf
        dx[1] = (x[0] - x[1] / R) / Cf
    elif b.op == ops.OP_CARGA_RL_3F:
        R, L = p[0], p[1]
        va, vb, vc = s[in0[0]], s[in0[1]], s[in0[2]]
        vn = (va + vb + vc) / 3.0
        dx[0] = (va - vn - R * x[0]) / L
        dx[1] = (vb - vn - R * x[1]) / L
    elif b.op == ops.OP_BATERIA:
        E0, K, Q, A, B, R, tau = p[:7]
        eta_c = p[8]
        i = s[in0[0]]
        di = i / 3600.0
        if i < 0.0:
            di = i * eta_c / 3600.0
        if (x[0] >= 0.9 * Q and di > 0.0) or (x[0] <= 0.1 * Q and di < 0.0):
            di = 0.0
        dx[0] = di
        dx[1] = (i - x[1]) / tau
        if p[9] > 0.5:
            dx[2] = B * abs(i) * (-x[2] + A)
        else:
            dx[2] = 0.0
        if len(p) >= 14 and p[10] > 0.0:
            R_eff = R * (1.0 + p[12] * (x[3] - 25.0))
            dx[3] = (i * i * R_eff - (x[3] - p[13]) / p[11]) / p[10]
        else:
            dx[3] = 0.0
    elif b.op == ops.OP_BATERIA_ECM:
        Q_nom = p[0]
        R0, R1, C1, R2, C2 = p[4], p[5], p[6], p[7], p[8]
        Np = p[10]
        n_ocv = int(p[11])
        ocv_soc = p[12:12 + 2*n_ocv]
        ocv_idx = 12 + 2*n_ocv
        R_th_pack = p[ocv_idx+6]
        C_th_pack = p[ocv_idx+7]
        T_amb = p[ocv_idx+8]
        i = s[in0[0]]
        soc, V_rc1, V_rc2, T_cell = x[0], x[1], x[2], x[3]
        i_cell = i / Np
        eta_c = 0.99
        di_dt = -i_cell / 3600.0
        if i < 0.0:
            di_dt = -i_cell * eta_c / 3600.0
        dx[0] = di_dt
        if (soc <= 0.0 and dx[0] < 0.0) or (soc >= 1.0 and dx[0] > 0.0):
            dx[0] = 0.0
        ocv = np.interp(soc, p[12:12+2*int(p[11]):2], p[13:12+2*int(p[11]):2])
        dx[1] = (i_cell - V_rc1 / p[5]) / p[6]
        dx[2] = (i_cell - V_rc2 / p[7]) / p[8]
        R0_eff = p[4] * (1.0 + 0.003 * (T_cell - 25.0))
        P_loss = i * i * R0_eff * p[9] * Np
        dx[3] = (P_loss - (T_cell - p[ocv_idx+8]) / p[ocv_idx+6]) / p[ocv_idx+7]
    elif b.op == ops.OP_MASA_TERMICA:
        C = p[0]
        suma = sum(s[i] for i in in0)
        if p[2] > 0.0:
            suma -= (x[0] - p[1]) / p[2]
        dx[0] = suma / C
    elif b.op == ops.OP_VEHICULO:
        mass, Cd, A, Crr, rho, g = p[0], p[1], p[2], p[3], p[4], p[5]
        gr, r_w = p[6], p[7]
        eff_g, eff_r = p[8], p[9]
        T_mot = s[in0[1]]
        grade = s[in0[2]] if b.n_in >= 3 and in0[2] >= 0 else 0.0
        v = x[0]
        eff = eff_g if T_mot >= 0.0 else eff_r
        F_drive = T_mot * gr * eff / r_w
        F_aero = 0.5 * rho * Cd * A * v * abs(v)
        sign_v = 1.0 if v > 1e-3 else (-1.0 if v < -1e-3 else 0.0)
        F_rod = mass * g * (Crr * sign_v * np.cos(grade) + np.sin(grade))
        dx[0] = (F_drive - F_aero - F_rod) / mass
        if v <= 1e-9 and v >= -1e-9 and dx[0] < 0.0 and F_drive >= -1e-9 and abs(grade) < 1e-9:
            dx[0] = 0.0
    elif b.op == ops.OP_INDUCTOR:
        dx[0] = s[in0[0]] / p[0]
    elif b.op == ops.OP_EJE_FLEXIBLE:
        dx[0] = s[in0[0]]
        dx[1] = s[in0[1]]
    elif b.op == ops.OP_MNA:
        pass
    elif b.op == ops.OP_MUTUAL_INDUCTOR:
        L1, L2, M = p[0], p[1], p[2]
        v1 = s[b.in_idx[0]]
        v2 = s[b.in_idx[1]]
        det = L1 * L2 - M * M
        if abs(det) > 1e-12:
            dx[0] = (L2 * x[0] - M * x[1] + v1 * L2 - v2 * M) / det
            dx[1] = (-M * x[0] + L1 * x[1] + v2 * L1 - v1 * M) / det
        else:
            dx[0] = 0.0
            dx[1] = 0.0
def _maq_out(b, ctx, x):
    s = ctx.sig
    p = b.param
    out = b.out_idx
    in0 = b.in_idx
    if b.op == ops.OP_MAQ_PMAC:
        Ld, Lq, lam, P = p[1], p[2], p[3], p[4]
        ext = p[7] > 0.5
        iqs, ids = x[0], x[1]
        wm = s[in0[3]] if ext else x[2]
        the = (P / 2) * s[in0[4]] if ext else x[3]
        al, be = _inv_park(ids, iqs, the)
        s[out[0]], s[out[1]], s[out[2]] = _inv_clarke(al, be)
        s[out[3]], s[out[4]] = iqs, ids
        s[out[5]], s[out[6]] = wm, the / (P / 2)
        s[out[7]] = the
        lam_d, _ = _pmac_lut(p, ids)
        s[out[8]] = 1.5 * (P / 2) * (lam_d * iqs - Lq * iqs * ids)
    elif b.op == ops.OP_MAQ_INDUCCION:
        rs, rr = p[0], p[1]
        Li00, Li01, Li11, P = p[2], p[3], p[4], p[6]
        Rc = p[10] if len(p) > 10 else 0.0
        has_Rc = Rc > 0.0
        ext = p[11] > 0.5 if len(p) > 11 else False
        lqs, lds, lqr, ldr = x[:4]
        wm = s[in0[3]] if ext else x[4]
        thr = s[in0[4]] if ext else x[5]

        if not has_Rc:
            iqs = Li00 * lqs + Li01 * lqr
            iqr = Li01 * lqs + Li11 * lqr
            ids = Li00 * lds + Li01 * ldr
            idr = Li01 * lds + Li11 * ldr
            P_cu = 1.5 * (rs * (iqs * iqs + ids * ids)
                          + rr * (iqr * iqr + idr * idr))
        else:
            Lm, Lls, Llr = p[12], p[13], p[14]
            lm_q, lm_d = x[6], x[7]
            iqs = (lqs - lm_q) / Lls
            ids = (lds - lm_d) / Lls
            iqr = (lqr - lm_q) / Llr
            idr = (ldr - lm_d) / Llr
            im_qs = iqs + iqr
            im_ds = ids + idr
            P_cu = 1.5 * (rs * (iqs * iqs + ids * ids)
                          + rr * (iqr * iqr + idr * idr))
            P_core = 1.5 * Rc * ((im_qs - lm_q / Lm) ** 2
                                 + (im_ds - lm_d / Lm) ** 2)
            P_cu += P_core

        s[out[0]], s[out[1]], s[out[2]] = _inv_clarke(ids, iqs)
        s[out[3]], s[out[4]] = iqs, ids
        s[out[5]], s[out[6]] = wm, thr
        s[out[7]] = 0.0
        s[out[8]] = 1.5 * (P / 2) * (lds * iqs - lqs * ids)
        if len(out) > 9:
            s[out[9]] = P_cu
        if len(out) > 12:
            alr, ber = _inv_park(idr, iqr, thr)
            s[out[10]], s[out[11]], s[out[12]] = _inv_clarke(alr, ber)
    elif b.op == ops.OP_MAQ_SINCRONA:
        Liq, Lid, P = p[8:17], p[17:26], p[5]
        ext = len(p) > 26 and p[26] > 0.5
        lqs, lkq1, lkq2, lds, lfd, lkd = x[:6]
        wm = s[in0[4]] if ext else x[6]
        the = (P / 2) * s[in0[5]] if ext else x[7]
        iqs = Liq[0] * lqs + Liq[1] * lkq1 + Liq[2] * lkq2
        ids = Lid[0] * lds + Lid[1] * lfd + Lid[2] * lkd
        al, be = _inv_park(ids, iqs, the)
        s[out[0]], s[out[1]], s[out[2]] = _inv_clarke(al, be)
        s[out[3]], s[out[4]] = iqs, ids
        s[out[5]], s[out[6]] = wm, the / (P / 2)
        s[out[7]] = the
        s[out[8]] = 1.5 * (P / 2) * (lds * iqs - lqs * ids)
    elif b.op == ops.OP_MAQ_CC:
        ra, rf, LAF = p[0], p[2], p[4]
        ext = len(p) > 8 and p[8] > 0.5
        wm = s[in0[2]] if ext else x[2]
        s[out[0]], s[out[1]] = x[0], x[1]
        s[out[2]] = wm
        s[out[3]] = s[in0[3]] if ext else x[3]
        s[out[4]] = LAF * x[1] * x[0]
        e = LAF * x[1] * wm
        s[out[5]] = e
        s[out[6]] = e + ra * x[0]
        if len(out) > 7:
            s[out[7]] = ra * x[0] * x[0] + rf * x[1] * x[1]
    elif b.op == ops.OP_MAQ_DC_PM:
        ra, Kt = p[0], p[2]
        ext = len(p) > 6 and p[6] > 0.5
        wm = s[in0[1]] if ext else x[1]
        s[out[0]] = x[0]
        s[out[1]] = wm
        s[out[2]] = s[in0[2]] if ext else x[2]
        s[out[3]] = Kt * x[0]
        e = Kt * wm
        s[out[4]] = e
        s[out[5]] = e + ra * x[0]
        if len(out) > 6:
            s[out[6]] = ra * x[0] * x[0]
    elif b.op == ops.OP_EJE_MECANICO:
        s[out[0]] = x[0]
        s[out[1]] = x[1]
    elif b.op == ops.OP_INTEGRADOR:
        s[out[0]] = x[0]
    elif b.op == ops.OP_LIM_RAPIDEZ:
        s[out[0]] = x[0]
    elif b.op in (ops.OP_POT_BUCK, ops.OP_POT_BOOST, ops.OP_POT_BUCKBOOST):
        s[out[0]] = x[1]
        s[out[1]] = x[0]
    elif b.op == ops.OP_POT_RECT_3F:
        Rint = p[2]
        va, vb, vc = s[in0[0]], s[in0[1]], s[in0[2]]
        vrec = max(va, vb, vc) - min(va, vb, vc)
        ich = max((vrec - x[0]) / Rint, 0.0)
        s[out[0]] = x[0]
        s[out[1]] = ich
    elif b.op == ops.OP_POT_INV_3F:
        for k in range(3):
            s[out[k]] = x[3 + k]
            s[out[3 + k]] = x[k]
    elif b.op == ops.OP_POT_INV_1F:
        s[out[0]] = x[1]
        s[out[1]] = x[0]
    elif b.op == ops.OP_CARGA_RL_3F:
        s[out[0]] = x[0]
        s[out[1]] = x[1]
        s[out[2]] = -(x[0] + x[1])
    elif b.op == ops.OP_BATERIA:
        E0, K, Q, A, B, Vcap = p[0], p[1], p[2], p[3], p[4], p[7]
        R = p[5]
        if len(p) >= 14 and p[10] > 0.0:
            R = R * (1.0 + p[12] * (x[3] - 25.0))
        qmax = 0.9 * Q
        it = min(max(x[0], 0.0), qmax)
        den1 = Q - it
        den2 = max(it - 0.1 * Q, 1e-9 * Q)
        ifi = x[1]
        exp_h = x[2] if p[9] > 0.5 else A * np.exp(-B * it)
        if ifi >= 0.0:
            E = E0 - K * Q * (it + ifi) / den1 + exp_h
        else:
            E = E0 - K * Q * ifi / den2 - K * Q * it / den1 + exp_h
            E = min(E, Vcap)
        s[out[0]] = E - R * s[in0[0]]
        s[out[1]] = 1.0 - it / Q
        s[out[2]] = x[3]
    elif b.op == ops.OP_BATERIA_ECM:
        Q_nom, V_nom, V_min, V_max = p[0], p[1], p[2], p[3]
        R0, R1, C1, R2, C2 = p[4], p[5], p[6], p[7], p[8]
        Ns, Np = p[9], p[10]
        n_ocv = int(p[11])
        ocv_soc = p[12:12 + 2*n_ocv]
        ocv_idx = 12 + 2*n_ocv
        I_chg_cont, I_dch_cont = p[ocv_idx], p[ocv_idx+1]
        T_min_chg, T_max_chg = p[ocv_idx+2], p[ocv_idx+3]
        T_min_dch, T_max_dch = p[ocv_idx+4], p[ocv_idx+5]
        R_th_pack, C_th_pack, T_amb = p[ocv_idx+6], p[ocv_idx+7], p[ocv_idx+8]
        i = s[in0[0]]
        soc, V_rc1, V_rc2, T_cell = x[0], x[1], x[2], x[3]
        i_cell = i / Np
        ocv = np.interp(soc, ocv_soc[::2], ocv_soc[1::2])
        R0_eff = R0 * (1.0 + 0.003 * (T_cell - 25.0))
        V_term_cell = ocv - V_rc1 - V_rc2 - R0_eff * i_cell
        V_term_pack = V_term_cell * p[9]
        V_min_pack = V_min * Ns
        V_max_pack = V_max * Ns
        V_term_pack = np.clip(V_term_pack, V_min_pack, V_max_pack)
        R0_eff = R0 * (1.0 + 0.003 * (T_cell - 25.0))
        P_loss = i * i * R0_eff * Ns * Np
        I_chg_lim = p[ocv_idx] * Np
        I_dch_lim = p[ocv_idx+1] * Np
        T_min_chg = p[ocv_idx+2]
        T_max_chg = p[ocv_idx+3]
        T_min_dch = p[ocv_idx+4]
        T_max_dch = p[ocv_idx+5]
        if T_cell < T_min_chg or T_cell > T_max_chg:
            I_chg_lim = 0.0
        if T_cell < T_min_dch or T_cell > T_max_dch:
            I_dch_lim = 0.0
        s[out[0]] = V_term_pack
        s[out[1]] = soc
        s[out[2]] = T_cell
        s[out[3]] = P_loss
        s[out[4]] = I_chg_lim
        s[out[5]] = I_dch_lim
    elif b.op == ops.OP_MASA_TERMICA:
        s[out[0]] = x[0]
    elif b.op == ops.OP_VEHICULO:
        mass, Cd, A, Crr, rho, g = p[0], p[1], p[2], p[3], p[4], p[5]
        gr, r_w = p[6], p[7]
        eff = p[8]
        v = x[0]
        omega_m = s[in0[0]]
        grade = s[in0[2]] if b.n_in >= 3 and in0[2] >= 0 else 0.0
        F_aero = 0.5 * rho * Cd * A * v * v
        F_rod = mass * g * (Crr * np.cos(grade) + np.sin(grade))
        s[out[0]] = (F_aero + F_rod) * r_w / (gr * eff)
        s[out[1]] = v
        s[out[2]] = v * 3.6
        s[out[3]] = omega_m
        v_ref = omega_m * r_w / gr
        s[out[4]] = (0.5 * rho * Cd * A * v_ref * v_ref + F_rod) \
                    * r_w / (gr * eff)
        s[out[5]] = grade
        s[out[6]] = v * gr / r_w
    elif b.op == ops.OP_INDUCTOR:
        s[out[0]] = x[0]
    elif b.op == ops.OP_CAPACITOR:
        s[out[0]] = x[0]
    elif b.op == ops.OP_EJE_FLEXIBLE:
        K, B = p[0], p[1]
        s[out[0]] = K * (x[0] - x[1]) + B * (s[in0[0]] - s[in0[1]])
    elif b.op == ops.OP_VCVS:
        gain = b.param[0] if b.param else 1.0
        vp = s[b.in_idx[0]]
        vn = s[b.in_idx[1]]
        s[b.out_idx[0]] = gain * (vp - vn)
    elif b.op == ops.OP_VCCS:
        gm = b.param[0] if b.param else 1.0
        vp = s[b.in_idx[0]]
        vn = s[b.in_idx[1]]
        s[b.out_idx[0]] = gm * (vp - vn)
    elif b.op == ops.OP_MUTUAL_INDUCTOR:
        s[b.out_idx[0]] = x[0]
        s[b.out_idx[1]] = x[1]
    elif b.op == ops.OP_MNA:
        pass
def simular(bloques, dt, t_fin, rec_idx, metodo=0, max_iter=50, tol=1e-9,
            w_opt=1.0, orden_estatico=None):
    n_steps = int(round(t_fin / dt)) + 1
    n_sig = max(
        (max(b.out_idx) + 1 if b.out_idx else 0) for b in bloques
    ) if bloques else 0
    n_sig = max(n_sig, max(rec_idx) + 1 if rec_idx else 0)
    ctx = _Ctx(bloques, dt, metodo, max_iter, tol, w_opt, n_sig)
    est = ctx.est
    idx = {id(b): i for i, b in enumerate(bloques)}
    estaticos = [b for b in bloques if b.op in ops.ES_ESTATICO]
    if orden_estatico is not None:
        estaticos = [bloques[k] for k in orden_estatico]
    dinam = [b for b in bloques if b.op in ops.ES_DINAMICO]
    for b in bloques:
        b.in_idx = list(b.in_idx)
    _fuentes(bloques, ctx)
    for i, b in enumerate(bloques):
        if b.op == ops.OP_RELAY:
            _relay_update(b, ctx, est[i])
        elif b.op == ops.OP_DIODO:
            _diodo_update(b, ctx, est[i])
        elif b.op == ops.OP_RETENEDOR:
            ctx.sig[b.out_idx[0]] = est[i][0]
        elif b.op == ops.OP_MAQ_ESTADOS:
            ctx.sig[b.out_idx[0]] = est[i][0]
        elif b.op in (ops.OP_MAQ_PMAC, ops.OP_MAQ_INDUCCION,
                      ops.OP_MAQ_SINCRONA, ops.OP_MAQ_CC, ops.OP_MAQ_DC_PM,
                      ops.OP_EJE_MECANICO, ops.OP_INTEGRADOR,
                      ops.OP_POT_BUCK, ops.OP_POT_BOOST, ops.OP_POT_BUCKBOOST,
                      ops.OP_POT_RECT_3F, ops.OP_POT_INV_3F, ops.OP_POT_INV_1F,
                      ops.OP_CARGA_RL_3F, ops.OP_BATERIA, ops.OP_BATERIA_ECM,
                      ops.OP_LIM_RAPIDEZ,
                      ops.OP_MASA_TERMICA, ops.OP_EJE_FLEXIBLE,
                      ops.OP_VEHICULO,
                      ops.OP_INDUCTOR, ops.OP_CAPACITOR,
                      ops.OP_MUTUAL_INDUCTOR):
            _maq_out(b, ctx, est[i])
        elif b.op == ops.OP_PLL:
            Kp, Ki, wff = b.param[0], b.param[1], b.param[2]
            al, be = _clarke(ctx.sig[b.in_idx[0]], ctx.sig[b.in_idx[1]],
                             ctx.sig[b.in_idx[2]])
            d, q = _park(al, be, est[i][0])
            ctx.sig[b.out_idx[0]] = wff + Kp * q + Ki * est[i][1]
            ctx.sig[b.out_idx[1]] = est[i][0]
    rec = np.zeros((len(rec_idx), n_steps))
    maxd = [0.0]
    for _ in range(ctx.max_iter):
        maxd[0] = 0.0
        for b in estaticos:
            _eval_estatico(b, ctx, maxd)
        if maxd[0] < ctx.tol:
            break
    for r, sig_i in enumerate(rec_idx):
        rec[r, 0] = ctx.sig[sig_i]
    t_next = [getattr(b, "t_offset", 0.0) for b in bloques]
    ops_update = {
        ops.OP_TF, ops.OP_PID, ops.OP_RELAY, ops.OP_DIODO,
        ops.OP_RETENEDOR, ops.OP_MAQ_ESTADOS, ops.OP_PLL,
        ops.OP_MNA, ops.OP_BOOST_PWM,
        ops.OP_RELE_50, ops.OP_RELE_51, ops.OP_RELE_86, ops.OP_DISYUNTOR_52,
        ops.OP_RELE_46, ops.OP_RELE_27, ops.OP_RELE_59, ops.OP_RELE_81,
        ops.OP_RELE_24, ops.OP_RELE_49,
    }
    def programado(i, b):
        ts = getattr(b, "Ts", 0.0)
        if ts <= 1e-12:
            return True
        if ctx.t < t_next[i] - 1e-12:
            return False
        t_next[i] += ts
        if t_next[i] < ctx.t:
            t_next[i] = ctx.t + ts
        return True
    for s in range(1, n_steps):
        ctx.t += dt
        _fuentes(bloques, ctx)
        maxd = [0.0]
        for _ in range(ctx.max_iter):
            maxd[0] = 0.0
            for b in estaticos:
                _eval_estatico(b, ctx, maxd)
            if maxd[0] < ctx.tol:
                break
        if maxd[0] >= ctx.tol:
            raise RuntimeError(
                "El lazo algebraico no convergio "
                f"(t = {ctx.t:.6g} s, max_iter = {ctx.max_iter}, "
                f"tol = {ctx.tol:g}). Revisa el modelo o ajusta "
                "Modelo(max_iter=..., tol=..., w_opt=...)."
            )
        for i, b in enumerate(bloques):
            if b.op not in ops.ES_DINAMICO or b.op in ops_update:
                continue
            if not programado(i, b):
                continue
            x = est[i]
            if b.op == ops.OP_TF:
                n = int(b.param[0])
                bd = b.param[1:1 + n + 1]
                ad = b.param[1 + n + 1:]
                u = ctx.sig[b.in_idx[0]]
                y = bd[0] * u
                for k in range(1, n + 1):
                    y += bd[k] * x[k - 1] - ad[k - 1] * x[n + k - 1]
                for k in range(n - 1, 0, -1):
                    x[k] = x[k - 1]
                x[0] = u
                for k in range(2 * n - 1, n, -1):
                    x[k] = x[k - 1]
                x[n] = y
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_PID:
                Kp, Ki, Kd, Tf, umin, umax = b.param
                e = ctx.sig[b.in_idx[0]]
                dt_b = b.Ts if getattr(b, "Ts", 0.0) > 1e-12 else ctx.dt
                ud = (Kd * (e - x[1]) + Tf * x[2]) / (Tf + dt_b)
                u = Kp * e + Ki * x[0] + ud
                if not (u >= umax and e > 0) and not (u <= umin and e < 0):
                    x[0] += dt_b * e
                x[1], x[2] = e, ud
                u = max(umin, min(umax, u))
                ctx.sig[b.out_idx[0]] = u
            elif b.op == ops.OP_RELAY:
                _relay_update(b, ctx, x)
            elif b.op == ops.OP_DIODO:
                _diodo_update(b, ctx, x)
            elif b.op == ops.OP_RETENEDOR:
                _retenedor_update(b, ctx, x)
            elif b.op == ops.OP_MAQ_ESTADOS:
                _maq_estados_update(b, ctx, x)
            elif b.op in (ops.OP_MAQ_PMAC, ops.OP_MAQ_INDUCCION,
                          ops.OP_MAQ_SINCRONA, ops.OP_MAQ_CC, ops.OP_MAQ_DC_PM,
                          ops.OP_EJE_MECANICO, ops.OP_INTEGRADOR,
                          ops.OP_POT_BUCK, ops.OP_POT_BOOST, ops.OP_POT_BUCKBOOST,
                          ops.OP_POT_RECT_3F, ops.OP_POT_INV_3F, ops.OP_POT_INV_1F,
                          ops.OP_CARGA_RL_3F, ops.OP_BATERIA, ops.OP_BATERIA_ECM,
                          ops.OP_LIM_RAPIDEZ,
                          ops.OP_MASA_TERMICA, ops.OP_EJE_FLEXIBLE,
                          ops.OP_VEHICULO,
                          ops.OP_INDUCTOR, ops.OP_CAPACITOR):
                dx = np.zeros(b.n_state)
                _maq_deriv(b, ctx, x, dx)
                if ctx.metodo == 0:
                    x += ctx.dt * dx
                else:
                    x2 = x + 0.5 * ctx.dt * dx
                    k2 = np.zeros(b.n_state)
                    _maq_deriv(b, ctx, x2, k2)
                    x3 = x + 0.5 * ctx.dt * k2
                    k3 = np.zeros(b.n_state)
                    _maq_deriv(b, ctx, x3, k3)
                    x4 = x + ctx.dt * k3
                    k4 = np.zeros(b.n_state)
                    _maq_deriv(b, ctx, x4, k4)
                    x += (ctx.dt / 6) * (dx + 2 * k2 + 2 * k3 + k4)
                _maq_out(b, ctx, x)
            elif b.op == ops.OP_PLL:
                _pll_update(b, ctx, x)
            elif b.op == ops.OP_UNIT_DELAY:
                x[0] = ctx.sig[b.in_idx[0]]
                ctx.sig[b.out_idx[0]] = x[0]
            elif b.op == ops.OP_DELAY:
                delay_len = int(b.param[0])
                if b.n_state > 1:
                    for k in range(delay_len - 1, 0, -1):
                        x[k] = x[k - 1]
                x[0] = ctx.sig[b.in_idx[0]]
                ctx.sig[b.out_idx[0]] = x[-1]
            elif b.op == ops.OP_TAPPED_DELAY:
                num_delays = int(b.param[0])
                u = ctx.sig[b.in_idx[0]]
                for k in range(num_delays - 1, 0, -1):
                    x[k] = x[k - 1]
                x[0] = u
                if b.param[3] > 0.5:
                    ctx.sig[b.out_idx[0]] = u
                    for k in range(num_delays):
                        ctx.sig[b.out_idx[k + 1]] = x[k]
                else:
                    for k in range(num_delays):
                        ctx.sig[b.out_idx[k]] = x[k]
            elif b.op == ops.OP_RESETTABLE_DELAY:
                delay_len = int(b.param[0])
                reset = ctx.sig[b.in_idx[1]]
                if reset > 0.5:
                    for k in range(delay_len):
                        x[k] = b.param[1]
                else:
                    if b.n_state > 1:
                        for k in range(delay_len - 1, 0, -1):
                            x[k] = x[k - 1]
                    x[0] = ctx.sig[b.in_idx[0]]
                ctx.sig[b.out_idx[0]] = x[-1]
            elif b.op == ops.OP_VAR_INTEGER_DELAY:
                max_delay = int(b.param[0])
                u = ctx.sig[b.in_idx[0]]
                d = int(ctx.sig[b.in_idx[1]])
                d = max(0, min(max_delay, d))
                for k in range(max_delay - 1, 0, -1):
                    x[k] = x[k - 1]
                x[0] = u
                ctx.sig[b.out_idx[0]] = x[d] if d < max_delay else 0.0
            elif b.op == ops.OP_DISCRETE_TIME_INTEGRATOR:
                method = int(b.param[0])
                gain = b.param[1]
                limit_output = b.param[3] > 0.5
                upper_sat = b.param[4]
                lower_sat = b.param[5]
                u = ctx.sig[b.in_idx[0]]
                if method == 0:  # Forward
                    x[0] += ctx.dt * gain * u
                elif method == 1:  # Backward
                    x[0] += ctx.dt * gain * ctx.sig[b.in_idx[0]]
                elif method == 2:  # Trapezoidal
                    x[0] += ctx.dt * gain * 0.5 * (u + ctx.sig[b.in_idx[0]])
                else:  # Accumulation
                    x[0] += gain * u
                if limit_output:
                    if x[0] > upper_sat:
                        x[0] = upper_sat
                    elif x[0] < lower_sat:
                        x[0] = lower_sat
                ctx.sig[b.out_idx[0]] = x[0]
            elif b.op == ops.OP_DISCRETE_TRANSFER_FCN:
                n = int(b.param[1])
                sample_time = b.param[0]
                u = ctx.sig[b.in_idx[0]]
                den = b.param[2:2+n+1]
                num = b.param[2+n+1:]
                y = num[0] * u
                for k in range(1, n+1):
                    if k < len(num):
                        y += num[k] * x[k-1]
                    if k <= len(den)-1:
                        y -= den[k] * x[n+k-1]
                for k in range(n-1, 0, -1):
                    x[k] = x[k-1]
                x[0] = u
                for k in range(2*n-1, n, -1):
                    x[k] = x[k-1]
                x[n] = y
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_DISCRETE_FILTER:
                n = int(b.param[1])
                sample_time = b.param[0]
                u = ctx.sig[b.in_idx[0]]
                den = b.param[2:2+n+1]
                num = b.param[2+n+1:]
                y = num[0] * u
                for k in range(1, n+1):
                    if k < len(num):
                        y += num[k] * x[k-1]
                    if k <= len(den)-1:
                        y -= den[k] * x[n+k-1]
                for k in range(n-1, 0, -1):
                    x[k] = x[k-1]
                x[0] = u
                for k in range(2*n-1, n, -1):
                    x[k] = x[k-1]
                x[n] = y
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_DISCRETE_FIR_FILTER:
                taps = int(b.param[1])
                sample_time = b.param[0]
                coeffs = b.param[2:]
                u = ctx.sig[b.in_idx[0]]
                for k in range(taps-1, 0, -1):
                    x[k] = x[k-1]
                x[0] = u
                y = 0.0
                for k in range(taps):
                    y += coeffs[k] * x[k]
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_DISCRETE_PID:
                Kp, Ki, Kd, Tf, umin, umax, sample_time = b.param
                e = ctx.sig[b.in_idx[0]]
                ud = (Kd * (e - x[1]) + Tf * x[2]) / (Tf + sample_time)
                u = Kp * e + Ki * x[0] + ud
                if not (u > umax and e > 0) and not (u < umin and e < 0):
                    x[0] += sample_time * e
                x[1], x[2] = e, ud
                u = max(umin, min(umax, u))
                ctx.sig[b.out_idx[0]] = u
            elif b.op == ops.OP_DISCRETE_STATE_SPACE:
                sample_time = b.param[0]
                n = int(b.param[1])
                m = int(b.param[2])
                p = int(b.param[3])
                A = np.array(b.param[4:4+n*n]).reshape(n, n)
                B = np.array(b.param[4+n*n:4+n*n+n*m]).reshape(n, m)
                C = np.array(b.param[4+n*n+n*m:4+n*n+n*m+p*n]).reshape(p, n)
                D = np.array(b.param[4+n*n+n*m+p*n:]).reshape(p, m)
                u_vec = np.array([ctx.sig[b.in_idx[k]] for k in range(m)])
                x_new = A @ x + B @ u_vec
                y_vec = C @ x_new + D @ u_vec
                x[:] = x_new
                for k in range(p):
                    ctx.sig[b.out_idx[k]] = y_vec[k]
            elif b.op == ops.OP_DISCRETE_ZERO_POLE:
                sample_time = b.param[0]
                nz = int(b.param[1])
                np_ = int(b.param[2])
                gain = b.param[3]
                zeros = b.param[4:4+nz]
                poles = b.param[4+nz:4+nz+np_]
                # Convert to transfer function and simulate
                u = ctx.sig[b.in_idx[0]]
                # Simplified: use direct form
                y = 0.0
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_DIFFERENCE:
                u = ctx.sig[b.in_idx[0]]
                y = u - x[0]
                x[0] = u
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_DISCRETE_DERIVATIVE:
                gain, ic, sample_time = b.param[0], b.param[1], b.param[2]
                u = ctx.sig[b.in_idx[0]]
                y = gain * (u - x[0]) / sample_time if sample_time > 0 else 0.0
                x[0] = u
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_MEMORY:
                u = ctx.sig[b.in_idx[0]]
                y = x[0]
                x[0] = u
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_ZERO_ORDER_HOLD:
                u = ctx.sig[b.in_idx[0]]
                x[0] = u
                ctx.sig[b.out_idx[0]] = x[0]
            elif b.op == ops.OP_TRANSFER_FCN_FIRST_ORDER:
                pole, sample_time = b.param[0], b.param[1]
                u = ctx.sig[b.in_idx[0]]
                y = pole * x[0] + u
                x[0] = y
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_TRANSFER_FCN_LEAD_LAG:
                zero, pole, sample_time = b.param[0], b.param[1], b.param[2]
                u = ctx.sig[b.in_idx[0]]
                y = (u - zero * x[0]) / (1 - pole) if pole != 1 else u
                x[0] = u
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_TRANSFER_FCN_REAL_ZERO:
                zero, sample_time = b.param[0], b.param[1]
                u = ctx.sig[b.in_idx[0]]
                y = u - zero * x[0]
                x[0] = u
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_PROPAGATION_DELAY:
                u = ctx.sig[b.in_idx[0]]
                d = ctx.sig[b.in_idx[1]]
                # Simplified: just pass through with delay
                y = x[0]
                x[0] = u
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_BACKLASH:
                u = ctx.sig[b.in_idx[0]]
                deadband = b.param[0]
                if x[0] == 0.0:
                    if u > deadband:
                        x[0] = u - deadband
                    elif u < -deadband:
                        x[0] = u + deadband
                    else:
                        x[0] = 0.0
                else:
                    if x[0] > 0 and u < x[0] - deadband:
                        x[0] = u + deadband
                    elif x[0] < 0 and u > x[0] + deadband:
                        x[0] = u - deadband
                ctx.sig[b.out_idx[0]] = x[0]
            elif b.op == ops.OP_RATE_LIMITER_DYNAMIC:
                u = ctx.sig[b.in_idx[0]]
                up = ctx.sig[b.in_idx[1]] * ctx.dt
                lo = ctx.sig[b.in_idx[2]] * ctx.dt
                x[0] += np.clip(u - x[0], lo, up)
                ctx.sig[b.out_idx[0]] = x[0]
            elif b.op == ops.OP_COUNTER_FREE:
                num_bits = int(b.param[0])
                max_val = 2 ** num_bits
                x[0] = (x[0] + 1) % max_val
                ctx.sig[b.out_idx[0]] = x[0]
            elif b.op == ops.OP_COUNTER_LIMITED:
                upper_limit = int(b.param[0])
                x[0] = (x[0] + 1) % (upper_limit + 1)
                ctx.sig[b.out_idx[0]] = x[0]
            elif b.op == ops.OP_DERIVATIVE:
                u = ctx.sig[b.in_idx[0]]
                y = (u - x[0]) / ctx.dt if ctx.dt > 0 else 0.0
                x[0] = u
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_STATE_SPACE:
                n = b.n_state
                m = b.n_in
                p = b.n_out
                A = np.array(b.param[3:3+n*n]).reshape(n, n)
                B = np.array(b.param[3+n*n:3+n*n+n*m]).reshape(n, m)
                C = np.array(b.param[3+n*n+n*m:3+n*n+n*m+p*n]).reshape(p, n)
                D = np.array(b.param[3+n*n+n*m+p*n:]).reshape(p, m)
                u_vec = np.array([ctx.sig[b.in_idx[k]] for k in range(m)])
                dx = A @ x + B @ u_vec
                y_vec = C @ x + D @ u_vec
                if ctx.metodo == 0:
                    x += ctx.dt * dx
                else:
                    x2 = x + 0.5 * ctx.dt * dx
                    k2 = A @ x2 + B @ u_vec
                    x3 = x + 0.5 * ctx.dt * k2
                    k3 = A @ x3 + B @ u_vec
                    x4 = x + ctx.dt * k3
                    k4 = A @ x4 + B @ u_vec
                    x += (ctx.dt / 6) * (dx + 2*k2 + 2*k3 + k4)
                for k in range(p):
                    ctx.sig[b.out_idx[k]] = y_vec[k]
            elif b.op == ops.OP_ZERO_POLE:
                # Convert zero-pole-gain to state-space and simulate
                u = ctx.sig[b.in_idx[0]]
                y = 0.0
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_TRANSPORT_DELAY:
                delay_time = b.param[0]
                # Simplified: use buffer
                y = x[0]
                x[0] = ctx.sig[b.in_idx[0]]
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_VAR_TIME_DELAY:
                u = ctx.sig[b.in_idx[0]]
                d = ctx.sig[b.in_idx[1]]
                y = x[0]
                x[0] = u
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_VAR_TRANSPORT_DELAY:
                u = ctx.sig[b.in_idx[0]]
                d = ctx.sig[b.in_idx[1]]
                y = x[0]
                x[0] = u
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_SECOND_ORDER_INTEGRATOR:
                limit_x = b.param[0] > 0.5
                upper_x = b.param[1]
                lower_x = b.param[2]
                limit_v = b.param[3] > 0.5
                upper_v = b.param[4]
                lower_v = b.param[5]
                a = ctx.sig[b.in_idx[0]]
                x[1] += ctx.dt * a
                if limit_v:
                    x[1] = np.clip(x[1], lower_v, upper_v)
                x[0] += ctx.dt * x[1]
                if limit_x:
                    x[0] = np.clip(x[0], lower_x, upper_x)
                ctx.sig[b.out_idx[0]] = x[0]
                ctx.sig[b.out_idx[1]] = x[1]
            elif b.op == ops.OP_FIRST_ORDER_HOLD:
                u = ctx.sig[b.in_idx[0]]
                x[0] = u
                ctx.sig[b.out_idx[0]] = x[0]
            elif b.op == ops.OP_DETECT_CHANGE:
                u = ctx.sig[b.in_idx[0]]
                y = 1.0 if u != x[0] else 0.0
                x[0] = u
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_DETECT_DECREASE:
                u = ctx.sig[b.in_idx[0]]
                y = 1.0 if u < x[0] else 0.0
                x[0] = u
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_DETECT_FALL_NEGATIVE:
                u = ctx.sig[b.in_idx[0]]
                y = 1.0 if u < 0 and x[0] >= 0 else 0.0
                x[0] = u
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_DETECT_FALL_NONPOSITIVE:
                u = ctx.sig[b.in_idx[0]]
                y = 1.0 if u <= 0 and x[0] > 0 else 0.0
                x[0] = u
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_DETECT_INCREASE:
                u = ctx.sig[b.in_idx[0]]
                y = 1.0 if u > x[0] else 0.0
                x[0] = u
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_DETECT_RISE_NONNEGATIVE:
                u = ctx.sig[b.in_idx[0]]
                y = 1.0 if u >= 0 and x[0] < 0 else 0.0
                x[0] = u
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_DETECT_RISE_POSITIVE:
                u = ctx.sig[b.in_idx[0]]
                y = 1.0 if u > 0 and x[0] <= 0 else 0.0
                x[0] = u
                ctx.sig[b.out_idx[0]] = y
        for _ in range(ctx.max_iter):
            maxd[0] = 0.0
            for b in estaticos:
                _eval_estatico(b, ctx, maxd)
            if maxd[0] < ctx.tol:
                break
        if maxd[0] >= ctx.tol:
            raise RuntimeError(
                "El lazo algebraico no convergio "
                f"(t = {ctx.t:.6g} s, max_iter = {ctx.max_iter}, "
                f"tol = {ctx.tol:g}). Revisa el modelo o ajusta "
                "Modelo(max_iter=..., tol=..., w_opt=...)."
            )
        for i, b in enumerate(bloques):
            if b.op not in ops_update:
                continue
            if not programado(i, b):
                continue
            x = est[i]
            if b.op == ops.OP_TF:
                n = int(b.param[0])
                bd = b.param[1:1 + n + 1]
                ad = b.param[1 + n + 1:]
                u = ctx.sig[b.in_idx[0]]
                y = bd[0] * u
                for k in range(1, n + 1):
                    y += bd[k] * x[k - 1] - ad[k - 1] * x[n + k - 1]
                for k in range(n - 1, 0, -1):
                    x[k] = x[k - 1]
                x[0] = u
                for k in range(2 * n - 1, n, -1):
                    x[k] = x[k - 1]
                x[n] = y
                ctx.sig[b.out_idx[0]] = y
            elif b.op == ops.OP_PID:
                Kp, Ki, Kd, Tf, umin, umax = b.param[:6]
                e = ctx.sig[b.in_idx[0]]
                dt_b = b.Ts if getattr(b, "Ts", 0.0) > 1e-12 else ctx.dt
                ud = (Kd * (e - x[1]) + Tf * x[2]) / (Tf + dt_b)
                u = Kp * e + Ki * x[0] + ud
                if not (u >= umax and e > 0) and not (u <= umin and e < 0):
                    x[0] += dt_b * e
                x[1], x[2] = e, ud
                ctx.sig[b.out_idx[0]] = max(umin, min(umax, u))
            elif b.op == ops.OP_RELAY:
                _relay_update(b, ctx, x)
            elif b.op == ops.OP_DIODO:
                _diodo_update(b, ctx, x)
            elif b.op == ops.OP_RETENEDOR:
                _retenedor_update(b, ctx, x)
            elif b.op == ops.OP_MAQ_ESTADOS:
                _maq_estados_update(b, ctx, x)
            elif b.op == ops.OP_PLL:
                _pll_update(b, ctx, x)
            elif b.op == ops.OP_BOOST_PWM:
                p = b.param
                La, Ra, Lb, C, Rbat, Vf, fsw = p[:7]
                Ea = ctx.sig[b.in_idx[0]] if len(b.in_idx) >= 1 and b.in_idx[0] >= 0 else 0.0
                duty = ctx.sig[b.in_idx[1]] if len(b.in_idx) >= 2 and b.in_idx[1] >= 0 else 0.0
                Vocv = ctx.sig[b.in_idx[2]] if len(b.in_idx) >= 3 and b.in_idx[2] >= 0 else 0.0
                if ctx.t <= ctx.dt * 1.5 and x[1] == 0.0 and Vocv > 0.0:
                    x[1] = Vocv
                iL, vC = x[0], x[1]
                if duty < 0.0:
                    duty = 0.0
                if duty > 0.95:
                    duty = 0.95
                Tsw = 1.0 / fsw
                phi = math.fmod(ctx.t, Tsw)
                if phi < 0.0:
                    phi += Tsw
                car = phi / Tsw
                gate = car < duty
                L_tot = La + Lb
                dt = ctx.dt
                g_bat = 1.0 / Rbat
                if gate:
                    iL = (iL + (dt / L_tot) * Ea) / (1.0 + (dt * Ra) / L_tot)
                    vC = (vC + (dt * g_bat / C) * Vocv) / (1.0 + dt * g_bat / C)
                elif iL > 1e-12 or Ea > (vC + Vf):
                    a11 = L_tot / dt + Ra
                    a22 = C / dt + g_bat
                    b1 = (L_tot / dt) * iL + Ea - Vf
                    b2 = (C / dt) * vC + g_bat * Vocv
                    det = a11 * a22 + 1.0
                    iL_next = (b1 * a22 - b2) / det
                    vC_next = (a11 * b2 + b1) / det
                    if iL_next <= 0.0:
                        iL = 0.0
                        vC = (vC + (dt * g_bat / C) * Vocv) / (1.0 + dt * g_bat / C)
                    else:
                        iL = iL_next
                        vC = vC_next
                else:
                    iL = 0.0
                    vC = (vC + (dt * g_bat / C) * Vocv) / (1.0 + dt * g_bat / C)
                if iL < 0.0:
                    iL = 0.0
                if vC < 0.0:
                    vC = 0.0
                x[0] = iL
                x[1] = vC
                ctx.sig[b.out_idx[0]] = vC
                ctx.sig[b.out_idx[1]] = iL
                ctx.sig[b.out_idx[2]] = (vC - Vocv) * g_bat
        for r, sig_i in enumerate(rec_idx):
            rec[r, s] = ctx.sig[sig_i]
    return rec
