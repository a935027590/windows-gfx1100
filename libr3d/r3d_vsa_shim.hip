/* R3D-owned shim for R4D's VSA kernels.
 *
 * R4D's VSA is written in gfx12 WMMA fragment terms.  The shim keeps the
 * algorithm and supplies the gfx11 WMMA calls: bf16/f16 fragments are widened
 * from 8 to 16 values per lane (lanes 16..31 replicate), int8 is widened the
 * same way, and the gfx12 fp8 WMMA is decoded to f16 and run on the gfx11 f16
 * WMMA.  The gfx11 D layout is mapped back to gfx12's.  libr4d is not modified.
 */
#include <hip/hip_runtime.h>
#include <cstdint>

typedef __bf16   r3d_vsa_v8bf __attribute__((ext_vector_type(8)));
typedef __bf16   r3d_vsa_v16bf __attribute__((ext_vector_type(16)));
typedef __fp16   r3d_vsa_v16hf __attribute__((ext_vector_type(16)));
typedef float    r3d_vsa_v8f __attribute__((ext_vector_type(8)));
typedef int      r3d_vsa_v2i __attribute__((ext_vector_type(2)));
typedef int      r3d_vsa_v4i __attribute__((ext_vector_type(4)));
typedef int      r3d_vsa_v8i __attribute__((ext_vector_type(8)));
typedef short    r3d_vsa_v8s __attribute__((ext_vector_type(8)));

/* Upstream r4d_common.h calls the gfx12 global_load_tr_b128 builtin directly.
 * Keep that R4D file unchanged on gfx11 by giving the call site the gfx11
 * 8x8 halfword transpose (the same fallback the R3D baseline uses). */
__device__ __forceinline__ r3d_vsa_v8s
r3d_vsa_load_tr_b128(const __attribute__((address_space(1))) r3d_vsa_v8s* p) {
    r3d_vsa_v8s own;
    __builtin_memcpy(&own, (const void*)p, sizeof(own));
    union { r3d_vsa_v8s f; uint32_t u[4]; } in;
    in.f = own;
    const int lane = (int)(threadIdx.x & 31u);
    const int j = lane & 7;
    const int base = lane & ~7;
    r3d_vsa_v8s out;
#pragma unroll
    for (int e = 0; e < 8; ++e) {
        const uint32_t src = __shfl_sync(0xffffffffffffffffull, in.u[j >> 1], base + e, 32);
        out[e] = (short)((src >> (16 * (j & 1))) & 0xffffu);
    }
    return out;
}

__device__ __forceinline__ uint32_t r3d_vsa_peer32(uint32_t v) {
    const int lane = (int)(threadIdx.x & 31u);
    return (uint32_t)__builtin_amdgcn_ds_bpermute((lane ^ 16) * 4, (int)v);
}
__device__ __forceinline__ int r3d_vsa_peeri(int v) {
    return (int)r3d_vsa_peer32((uint32_t)v);
}
__device__ __forceinline__ float r3d_vsa_peerf(float v) {
    return __builtin_bit_cast(float, r3d_vsa_peer32(__builtin_bit_cast(uint32_t, v)));
}

union r3d_vsa_u16b { uint32_t u[8]; r3d_vsa_v16bf f; };
union r3d_vsa_u16hf { uint32_t u[8]; r3d_vsa_v16hf f; };

__device__ __forceinline__ float r3d_vsa_e4m3(uint32_t b) {
    const uint32_t sign = (b & 0x80u) << 24;
    const uint32_t ex = (b >> 3) & 0x0fu;
    const uint32_t mn = b & 0x07u;
    const float nrm = __uint_as_float(((ex + 120u) << 23) | (mn << 20));
    const float sub = (float)mn * (1.0f / 512.0f);
    return __uint_as_float(__float_as_uint(ex ? nrm : sub) | sign);
}

__device__ __forceinline__ uint32_t r3d_vsa_e4m3_pack(float f) {
    const uint32_t u = __builtin_bit_cast(uint32_t, f);
    const uint32_t s = (u >> 24) & 0x80u;
    const uint32_t a = u & 0x7fffffffu;
    if (a > 0x7f800000u) return s | 0x7fu;
    if (a >= 0x43e00000u) return s | 0x7eu;
    const int e = (int)(a >> 23) - 127;
    uint32_t m = a & 0x7fffffu;
    if (e < -10) return s;
    if (e < -6) {
        const int sh = -6 - e + 20;
        m |= 0x800000u;
        const uint32_t lo = m & ((1u << sh) - 1u);
        uint32_t q = m >> sh;
        const uint32_t half = 1u << (sh - 1);
        if (lo > half || (lo == half && (q & 1u))) ++q;
        return s | q;
    }
    uint32_t q = m >> 20;
    const uint32_t lo = m & 0xfffffu;
    if (lo > 0x80000u || (lo == 0x80000u && (q & 1u))) ++q;
    int ee = e + 7;
    if (q == 0x8u) { q = 0; ++ee; }
    if (ee > 15 || (ee == 15 && q >= 7u)) return s | 0x7eu;
    return s | ((uint32_t)ee << 3) | q;
}

__device__ __forceinline__ int r3d_vsa_pk_fp8(float lo, float hi, int old, bool word_sel) {
    const uint32_t pair = r3d_vsa_e4m3_pack(lo) | (r3d_vsa_e4m3_pack(hi) << 8);
    const uint32_t o = (uint32_t)old;
    return (int)(word_sel ? (o & 0x0000ffffu) | (pair << 16) : (o & 0xffff0000u) | pair);
}

__device__ __forceinline__ void r3d_vsa_map_out(r3d_vsa_v8f d, r3d_vsa_v8f c,
                                                r3d_vsa_v8f& o) {
    const int lane = (int)(threadIdx.x & 31u);
    if (lane < 16) {
        o[0] = d[0]; o[1] = r3d_vsa_peerf(d[0]);
        o[2] = d[1]; o[3] = r3d_vsa_peerf(d[1]);
        o[4] = d[2]; o[5] = r3d_vsa_peerf(d[2]);
        o[6] = d[3]; o[7] = r3d_vsa_peerf(d[3]);
    } else {
        o[0] = d[4]; o[1] = r3d_vsa_peerf(d[4]);
        o[2] = d[5]; o[3] = r3d_vsa_peerf(d[5]);
        o[4] = d[6]; o[5] = r3d_vsa_peerf(d[6]);
        o[6] = d[7]; o[7] = r3d_vsa_peerf(d[7]);
    }
#pragma unroll
    for (int e = 0; e < 8; ++e) o[e] += c[e];
}

__device__ __forceinline__ r3d_vsa_v8f r3d_vsa_wmma_bf16(r3d_vsa_v8bf a, r3d_vsa_v8bf b,
                                                         r3d_vsa_v8f c) {
    const int lane = (int)(threadIdx.x & 31u);
    const uint4 ao = __builtin_bit_cast(uint4, a);
    const uint4 bo = __builtin_bit_cast(uint4, b);
    const uint4 ap = {r3d_vsa_peer32(ao.x), r3d_vsa_peer32(ao.y),
                      r3d_vsa_peer32(ao.z), r3d_vsa_peer32(ao.w)};
    const uint4 bp = {r3d_vsa_peer32(bo.x), r3d_vsa_peer32(bo.y),
                      r3d_vsa_peer32(bo.z), r3d_vsa_peer32(bo.w)};
    r3d_vsa_u16b ua, ub;
    if (lane < 16) {
        ua.u[0] = ao.x; ua.u[1] = ao.y; ua.u[2] = ao.z; ua.u[3] = ao.w;
        ua.u[4] = ap.x; ua.u[5] = ap.y; ua.u[6] = ap.z; ua.u[7] = ap.w;
        ub.u[0] = bo.x; ub.u[1] = bo.y; ub.u[2] = bo.z; ub.u[3] = bo.w;
        ub.u[4] = bp.x; ub.u[5] = bp.y; ub.u[6] = bp.z; ub.u[7] = bp.w;
    } else {
        ua.u[0] = ap.x; ua.u[1] = ap.y; ua.u[2] = ap.z; ua.u[3] = ap.w;
        ua.u[4] = ao.x; ua.u[5] = ao.y; ua.u[6] = ao.z; ua.u[7] = ao.w;
        ub.u[0] = bp.x; ub.u[1] = bp.y; ub.u[2] = bp.z; ub.u[3] = bp.w;
        ub.u[4] = bo.x; ub.u[5] = bo.y; ub.u[6] = bo.z; ub.u[7] = bo.w;
    }
    const r3d_vsa_v8f zero = (r3d_vsa_v8f){0, 0, 0, 0, 0, 0, 0, 0};
    const r3d_vsa_v8f d = __builtin_amdgcn_wmma_f32_16x16x16_bf16_w32(ua.f, ub.f, zero);
    r3d_vsa_v8f o;
    r3d_vsa_map_out(d, c, o);
    return o;
}

__device__ __forceinline__ r3d_vsa_v8i r3d_vsa_wmma_i8(bool, r3d_vsa_v2i a, bool,
                                                       r3d_vsa_v2i b, r3d_vsa_v8i c, bool) {
    const int lane = (int)(threadIdx.x & 31u);
    const r3d_vsa_v4i af = (lane < 16)
        ? (r3d_vsa_v4i){a[0], a[1], r3d_vsa_peeri(a[0]), r3d_vsa_peeri(a[1])}
        : (r3d_vsa_v4i){r3d_vsa_peeri(a[0]), r3d_vsa_peeri(a[1]), a[0], a[1]};
    const r3d_vsa_v4i bf = (lane < 16)
        ? (r3d_vsa_v4i){b[0], b[1], r3d_vsa_peeri(b[0]), r3d_vsa_peeri(b[1])}
        : (r3d_vsa_v4i){r3d_vsa_peeri(b[0]), r3d_vsa_peeri(b[1]), b[0], b[1]};
    const r3d_vsa_v8i zero = (r3d_vsa_v8i){0, 0, 0, 0, 0, 0, 0, 0};
    const r3d_vsa_v8i d = __builtin_amdgcn_wmma_i32_16x16x16_iu8_w32(true, af, true, bf, zero, false);
    r3d_vsa_v8i o;
    if (lane < 16) {
        o[0] = d[0]; o[1] = r3d_vsa_peeri(d[0]);
        o[2] = d[1]; o[3] = r3d_vsa_peeri(d[1]);
        o[4] = d[2]; o[5] = r3d_vsa_peeri(d[2]);
        o[6] = d[3]; o[7] = r3d_vsa_peeri(d[3]);
    } else {
        o[0] = d[4]; o[1] = r3d_vsa_peeri(d[4]);
        o[2] = d[5]; o[3] = r3d_vsa_peeri(d[5]);
        o[4] = d[6]; o[5] = r3d_vsa_peeri(d[6]);
        o[6] = d[7]; o[7] = r3d_vsa_peeri(d[7]);
    }
#pragma unroll
    for (int e = 0; e < 8; ++e) o[e] += c[e];
    return o;
}

__device__ __forceinline__ r3d_vsa_v8f r3d_vsa_wmma_fp8(r3d_vsa_v2i a, r3d_vsa_v2i b,
                                                         r3d_vsa_v8f c) {
    const int lane = (int)(threadIdx.x & 31u);
    const uint32_t aw[2] = {(uint32_t)a[0], (uint32_t)a[1]};
    const uint32_t bw[2] = {(uint32_t)b[0], (uint32_t)b[1]};
    const uint32_t ap[2] = {r3d_vsa_peer32(aw[0]), r3d_vsa_peer32(aw[1])};
    const uint32_t bp[2] = {r3d_vsa_peer32(bw[0]), r3d_vsa_peer32(bw[1])};
    uint32_t ab[4], bb[4];
    if (lane < 16) {
        ab[0] = aw[0]; ab[1] = aw[1]; ab[2] = ap[0]; ab[3] = ap[1];
        bb[0] = bw[0]; bb[1] = bw[1]; bb[2] = bp[0]; bb[3] = bp[1];
    } else {
        ab[0] = ap[0]; ab[1] = ap[1]; ab[2] = aw[0]; ab[3] = aw[1];
        bb[0] = bp[0]; bb[1] = bp[1]; bb[2] = bw[0]; bb[3] = bw[1];
    }
    __fp16 ha[16], hb[16];
#pragma unroll
    for (int i = 0; i < 4; ++i) {
#pragma unroll
        for (int j = 0; j < 4; ++j) {
            ha[4 * i + j] = (__fp16)r3d_vsa_e4m3((ab[i] >> (8 * j)) & 0xffu);
            hb[4 * i + j] = (__fp16)r3d_vsa_e4m3((bb[i] >> (8 * j)) & 0xffu);
        }
    }
    r3d_vsa_u16hf ua, ub;
#pragma unroll
    for (int i = 0; i < 8; ++i) { ua.u[i] = 0; ub.u[i] = 0; }
    for (int i = 0; i < 16; ++i) {
        const uint32_t sha = (uint32_t)(uint16_t)ha[i];
        const uint32_t shb = (uint32_t)(uint16_t)hb[i];
        ua.u[i >> 1] |= (i & 1) ? (sha << 16) : sha;
        ub.u[i >> 1] |= (i & 1) ? (shb << 16) : shb;
    }
    const r3d_vsa_v8f zero = (r3d_vsa_v8f){0, 0, 0, 0, 0, 0, 0, 0};
    const r3d_vsa_v8f d = __builtin_amdgcn_wmma_f32_16x16x16_f16_w32(ua.f, ub.f, zero);
    r3d_vsa_v8f o;
    r3d_vsa_map_out(d, c, o);
    return o;
}

#define __builtin_amdgcn_wmma_f32_16x16x16_bf16_w32_gfx12 r3d_vsa_wmma_bf16
#define __builtin_amdgcn_wmma_i32_16x16x16_iu8_w32_gfx12   r3d_vsa_wmma_i8
#define __builtin_amdgcn_wmma_f32_16x16x16_fp8_fp8_w32_gfx12 r3d_vsa_wmma_fp8
#define __builtin_amdgcn_cvt_pk_fp8_f32 r3d_vsa_pk_fp8
#define __builtin_amdgcn_global_load_tr_b128_v8i16 r3d_vsa_load_tr_b128
#include "../libr4d/r4d_vsa.hip"
#undef __builtin_amdgcn_wmma_f32_16x16x16_bf16_w32_gfx12
#undef __builtin_amdgcn_wmma_i32_16x16x16_iu8_w32_gfx12
#undef __builtin_amdgcn_wmma_f32_16x16x16_fp8_fp8_w32_gfx12
#undef __builtin_amdgcn_cvt_pk_fp8_f32
#undef __builtin_amdgcn_global_load_tr_b128_v8i16
