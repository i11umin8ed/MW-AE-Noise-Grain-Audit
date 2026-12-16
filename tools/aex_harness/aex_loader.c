/* Run routines of After Effects' Windows Add Grain plug-in (AddGrain.aex, x86-64) directly, on an x86-64 Linux
   machine, so that their output can be compared with tools/addgrain_noise.py. Built and driven by aex_check.py.

   What it does: it maps the plug-in file into memory the way Windows would (sections at their addresses, relocations
   if the preferred address is taken), points the plug-in's imports at stand-ins, and calls single routines by their
   address with the Windows x64 calling convention (GCC's ms_abi). No Adobe code is in this file; the plug-in is read
   from the path given at run time.

   What it does not do: it never calls DllMain, the C runtime start-up or the effect's entry point, and no After
   Effects host is involved. Of the plug-in's imports only these are provided, from this machine's C library: logf,
   sqrt, sqrtf, expf, clock, GetTickCount, and C++ operator new and delete (used by the 2014 noise node and image
   buffer code). Every other import points to a trap that stops the program, so any other call would be seen. The
   routines called here use no other import (read from their machine code before this was written; the counters
   below show which stand-ins were called).

   For the 2014 build, ag_noise_buffer uses the plug-in's own objects the way a real render does (see the comment
   above it): the noise node from its own factory and an image buffer from its own constructor. The one part this
   file supplies is the host's memory callbacks (plain memory), installed with the plug-in's own setter.

   Stand-ins that matter for the numbers: the Gaussian routine calls logf. Windows' logf is replaced here by this
   machine's logf (mode 0) or by the 64-bit log rounded to 32 bits (mode 1). The two can differ in the last bit of a
   value; aex_check.py reports how many values that changes. */
#define _GNU_SOURCE
#include <errno.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#ifndef MAP_FIXED_NOREPLACE
#define MAP_FIXED_NOREPLACE 0x100000
#endif
#define MSABI __attribute__((ms_abi))

static uint8_t *image;          /* the mapped plug-in */
static size_t image_size;
static uint64_t preferred_base;
static int logf_mode;
static long logf_calls, clock_calls, sqrt_calls;
static char last_error[512];

/* ---------- stand-ins for the plug-in's imports (Windows x64 convention) ---------- */
static MSABI float hook_logf(float x) {
    ++logf_calls;
    return logf_mode == 1 ? (float)log((double)x) : logf(x);
}
static MSABI double hook_sqrt(double x) { ++sqrt_calls; return sqrt(x); }
static MSABI float hook_sqrtf(float x) { ++sqrt_calls; return sqrtf(x); }
static MSABI float hook_expf(float x) { return expf(x); }
static MSABI int32_t hook_clock(void) { ++clock_calls; return (int32_t)clock(); }   /* Windows clock_t is 32-bit */
static MSABI uint32_t hook_tickcount(void) { ++clock_calls; return (uint32_t)(clock() / (CLOCKS_PER_SEC / 1000)); }
static long new_calls, delete_calls;
static MSABI void *hook_new(uint64_t n) { ++new_calls; return malloc(n ? n : 1); }       /* operator new */
static MSABI void hook_delete(void *p) { ++delete_calls; free(p); }                       /* operator delete */
long ag_new_calls(void) { return new_calls; }
long ag_delete_calls(void) { return delete_calls; }
static MSABI void hook_trap(void) {
    fprintf(stderr, "aex_loader: the plug-in called an import that this harness does not provide; stopping\n");
    abort();
}

static uint16_t rd16(const uint8_t *p) { uint16_t v; memcpy(&v, p, 2); return v; }
static uint32_t rd32(const uint8_t *p) { uint32_t v; memcpy(&v, p, 4); return v; }
static uint64_t rd64(const uint8_t *p) { uint64_t v; memcpy(&v, p, 8); return v; }

const char *ag_error(void) { return last_error; }
uint64_t ag_base(void) { return (uint64_t)(uintptr_t)image; }
uint64_t ag_preferred_base(void) { return preferred_base; }
void ag_set_logf_mode(int mode) { logf_mode = mode; }
long ag_logf_calls(void) { return logf_calls; }
long ag_clock_calls(void) { return clock_calls; }

/* Copy n bytes of the mapped image at rva (for checks of the code before it is called). */
int ag_peek(uint32_t rva, uint8_t *out, int n) {
    if (!image || (size_t)rva + (size_t)n > image_size) return -1;
    memcpy(out, image + rva, (size_t)n);
    return 0;
}

/* Map the plug-in. Returns 0, or -1 with ag_error() set. imports_out (optional) receives "dll!name=provided|trap"
   lines. */
int ag_load(const char *path, char *imports_out, int imports_cap) {
    FILE *f = fopen(path, "rb");
    if (!f) { snprintf(last_error, sizeof last_error, "cannot open %s: %s", path, strerror(errno)); return -1; }
    fseek(f, 0, SEEK_END);
    long fsize = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t *buf = malloc((size_t)fsize);
    if (!buf || fread(buf, 1, (size_t)fsize, f) != (size_t)fsize) { fclose(f); free(buf); snprintf(last_error, sizeof last_error, "read failed"); return -1; }
    fclose(f);

    if (fsize < 0x40 || buf[0] != 'M' || buf[1] != 'Z') { snprintf(last_error, sizeof last_error, "not a PE file"); free(buf); return -1; }
    const uint8_t *pe = buf + rd32(buf + 0x3c);
    if (memcmp(pe, "PE\0\0", 4) != 0 || rd16(pe + 4) != 0x8664) { snprintf(last_error, sizeof last_error, "not an x86-64 PE file"); free(buf); return -1; }
    int nsec = rd16(pe + 6);
    int optsz = rd16(pe + 20);
    const uint8_t *opt = pe + 24;
    if (rd16(opt) != 0x20b) { snprintf(last_error, sizeof last_error, "not PE32+"); free(buf); return -1; }
    preferred_base = rd64(opt + 24);
    image_size = rd32(opt + 56);
    uint32_t headers_size = rd32(opt + 60);
    uint32_t ndirs = rd32(opt + 108);
    const uint8_t *dirs = opt + 112;
    uint32_t imp_rva = ndirs > 1 ? rd32(dirs + 8) : 0;
    uint32_t rel_rva = ndirs > 5 ? rd32(dirs + 40) : 0, rel_size = ndirs > 5 ? rd32(dirs + 44) : 0;
    const uint8_t *sec = opt + optsz;

    void *want = (void *)(uintptr_t)preferred_base;
    void *m = mmap(want, image_size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
    if (m != MAP_FAILED && m != want) { munmap(m, image_size); m = MAP_FAILED; }
    if (m == MAP_FAILED) m = mmap(NULL, image_size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (m == MAP_FAILED) { snprintf(last_error, sizeof last_error, "mmap failed: %s", strerror(errno)); free(buf); return -1; }
    image = m;

    memcpy(image, buf, headers_size);
    for (int i = 0; i < nsec; ++i) {
        const uint8_t *s = sec + 40 * i;
        uint32_t va = rd32(s + 12), raw = rd32(s + 16), off = rd32(s + 20);
        if (raw && va < image_size) {
            size_t n = raw;
            if (va + n > image_size) n = image_size - va;
            memcpy(image + va, buf + off, n);
        }
    }

    /* relocations, only if the image is not at its preferred address */
    int64_t delta = (int64_t)((uintptr_t)image - preferred_base);
    if (delta && rel_rva) {
        uint32_t pos = 0;
        while (pos + 8 <= rel_size) {
            uint32_t page = rd32(image + rel_rva + pos), block = rd32(image + rel_rva + pos + 4);
            if (block < 8) break;
            for (uint32_t k = 8; k < block; k += 2) {
                uint16_t e = rd16(image + rel_rva + pos + k);
                if ((e >> 12) == 10) { uint64_t v = rd64(image + page + (e & 0xfff)) + (uint64_t)delta; memcpy(image + page + (e & 0xfff), &v, 8); }
                else if ((e >> 12) != 0) { snprintf(last_error, sizeof last_error, "unknown relocation type %d", e >> 12); free(buf); return -1; }
            }
            pos += block;
        }
    }

    /* imports */
    int used = 0;
    if (imports_out && imports_cap) imports_out[0] = 0;
    for (uint32_t d = imp_rva; imp_rva && rd32(image + d + 12); d += 20) {
        const char *dll = (const char *)image + rd32(image + d + 12);
        uint32_t lookup = rd32(image + d) ? rd32(image + d) : rd32(image + d + 16);
        uint32_t iat = rd32(image + d + 16);
        for (int k = 0;; ++k) {
            uint64_t t = rd64(image + lookup + 8 * k);
            if (!t) break;
            const char *name = (t >> 63) ? "(by ordinal)" : (const char *)image + (uint32_t)t + 2;
            void *fn = (void *)hook_trap;
            if (!(t >> 63)) {
                if (!strcmp(name, "logf")) fn = (void *)hook_logf;
                else if (!strcmp(name, "sqrt")) fn = (void *)hook_sqrt;
                else if (!strcmp(name, "sqrtf")) fn = (void *)hook_sqrtf;
                else if (!strcmp(name, "expf")) fn = (void *)hook_expf;
                else if (!strcmp(name, "clock")) fn = (void *)hook_clock;
                else if (!strcmp(name, "GetTickCount")) fn = (void *)hook_tickcount;   /* 2014: seed 0 */
                else if (!strcmp(name, "??2@YAPEAX_K@Z")) fn = (void *)hook_new;       /* operator new(size_t) */
                else if (!strcmp(name, "??3@YAXPEAX@Z")) fn = (void *)hook_delete;     /* operator delete(void*) */
            }
            uint64_t v = (uint64_t)(uintptr_t)fn;
            memcpy(image + iat + 8 * k, &v, 8);
            if (imports_out && fn != (void *)hook_trap && used < imports_cap - 1)
                used += snprintf(imports_out + used, (size_t)(imports_cap - used), "%s!%s\n", dll, name);
        }
    }

    /* page protections from the section flags */
    mprotect(image, headers_size, PROT_READ);
    for (int i = 0; i < nsec; ++i) {
        const uint8_t *s = sec + 40 * i;
        uint32_t va = rd32(s + 12), vs = rd32(s + 8), ch = rd32(s + 36);
        size_t len = (vs + 0xfff) & ~(size_t)0xfff;
        int prot = PROT_READ | ((ch & 0x20000000) ? PROT_EXEC : 0) | ((ch & 0x80000000) ? PROT_WRITE : 0);
        if (mprotect(image + va, len, prot)) { snprintf(last_error, sizeof last_error, "mprotect failed: %s", strerror(errno)); free(buf); return -1; }
    }
    free(buf);
    return 0;
}

/* ---------- the routines, by address (relative to the image base) ---------- */
typedef MSABI void (*setseed_fn)(void *self, int32_t seed);
typedef MSABI float (*draw_fn)(void *self);
typedef MSABI void (*row_fn)(void *ctx, int32_t y);

static uint32_t rva_setseed, rva_uniform, rva_gauss, rva_row;
void ag_set_routines(uint32_t setseed, uint32_t uniform, uint32_t gauss, uint32_t row) {
    rva_setseed = setseed; rva_uniform = uniform; rva_gauss = gauss; rva_row = row;
}

/* The generator object as the plug-in lays it out: 0 first state, 4 second state, 8 last value, 0xc table of 32,
   0x8c flag "second Gaussian value kept", 0x90 the kept value. 0x100 bytes leaves room. */
typedef struct { _Alignas(16) uint8_t bytes[0x100]; } Generator;

/* n draws of the plug-in's uniform routine (or Gaussian routine) after its own setSeed(seed), per seed. */
static void draws(uint32_t rva, const int32_t *seeds, int nseeds, int n, float *out) {
    setseed_fn seed_fn = (setseed_fn)(image + rva_setseed);
    draw_fn draw = (draw_fn)(image + rva);
    for (int s = 0; s < nseeds; ++s) {
        Generator g;
        memset(&g, 0, sizeof g);
        seed_fn(&g, seeds[s]);
        for (int i = 0; i < n; ++i) out[(size_t)s * n + i] = draw(&g);
    }
}
void ag_uniform(const int32_t *seeds, int nseeds, int n, float *out) { draws(rva_uniform, seeds, nseeds, n, out); }
void ag_gaussian(const int32_t *seeds, int nseeds, int n, float *out) { draws(rva_gauss, seeds, nseeds, n, out); }

/* One row of the plug-in's noise routine. The routine reads a small context:
     0x00 x of the first pixel (layer pixels), 0x04 added to the row number, 0x18 pointer to the image access,
     0x20 values per pixel, 0x24 1 = Gaussian, 0 = uniform minus 0.5, 0x28 node seed, 0x2c offset, 0x30 gain
   and from the image access: 0x80 start of row 0, 0x88 end of row 0, 0x94 bytes per row. Each value written is
   draw x gain + offset (32-bit floats). */
void ag_row(int32_t x0, int32_t y, int width, int nchan, int gaussian, int32_t node_seed, float gain, float offset,
            float *out) {
    _Alignas(16) uint8_t ctx[0x100], access[0x100];
    memset(ctx, 0, sizeof ctx);
    memset(access, 0, sizeof access);
    float *start = out, *end = out + (size_t)width * nchan;
    int32_t stride = 0;                              /* the row number is used only for the seed */
    memcpy(access + 0x80, &start, 8);
    memcpy(access + 0x88, &end, 8);
    memcpy(access + 0x94, &stride, 4);
    void *acc = access;
    int32_t zero = 0;
    uint32_t nc = (uint32_t)nchan;
    memcpy(ctx + 0x00, &x0, 4);
    memcpy(ctx + 0x04, &zero, 4);
    memcpy(ctx + 0x18, &acc, 8);
    memcpy(ctx + 0x20, &nc, 4);
    ctx[0x24] = (uint8_t)(gaussian != 0);
    memcpy(ctx + 0x28, &node_seed, 4);
    memcpy(ctx + 0x2c, &offset, 4);
    memcpy(ctx + 0x30, &gain, 4);
    ((row_fn)(image + rva_row))(ctx, y);
}

/* ---------- 2014: the noise node, as a real render uses it ----------
   In a real render the 2014 plug-in builds a chain of image nodes: the effect's render (0x423e30) and the grain
   builder (0x405170). The noise comes from NoiseNode objects made by NoiseNode's factory (0x412610), which the grain
   builder calls at 0x4051f2 and 0x405213 with offset 0, gain 2 and Gaussian noise on. A node draws into an
   ImageLib_ImageBuffer, the plug-in's own buffer class, in 32-bit float with three values per pixel:
   FloatClippingNode::render (0x42ac90) converts the image it is given to float (0x421680) and makes its input
   buffer in that format; FadeNode::render (0x40fd80) and BufferNode::render (0x42aa10) pass the format on to the
   noise nodes; and the alpha channel is taken off before that (AddAlphaNode::render 0x41d830).

   ag_noise_buffer does the same with the plug-in's own code. It:
     - installs the host's memory callbacks (plain memory here) with the plug-in's own setter (0x4285c0), and removes
       them afterwards with its own clearer (0x4285e0);
     - makes the node with NoiseNode's factory and calls the render method that the node's own function table holds
       (checked to be NoiseNode::render, 0x4132f0); NoiseNode::render then wraps the buffer in its pass-through
       object (0x421680), locks it with the buffer's own lock method, draws, and unlocks;
     - makes the buffer with ImageLib_ImageBuffer's constructor (0x424890), giving it the format that the plug-in's
       own code produces (written out in the code below), and destroys it with the buffer's destructor (0x424bf0);
     - deletes the node through its own function table.
   What this file still sets by hand: the format block, the rectangle, and the callbacks. */
typedef MSABI void *(*make_noise_fn)(float offset, float gain, uint8_t gaussian, int32_t seed);
typedef MSABI void (*render_fn)(void *node, void *buffer, const int32_t *rect);
typedef MSABI void *(*delete_fn)(void *self, uint32_t flags);
typedef MSABI void *(*buffer_ctor_fn)(void *self, const void *format, const int32_t *rect);
typedef MSABI void (*buffer_dtor_fn)(void *self);
typedef MSABI void *(*set_callbacks_fn)(void *scope, void *callbacks);
typedef MSABI void (*clear_callbacks_fn)(void);

static uint32_t rva_make_noise, rva_render, rva_buffer_ctor, rva_buffer_dtor, rva_set_callbacks, rva_clear_callbacks;
void ag_set_2014(uint32_t make_noise, uint32_t render, uint32_t buffer_ctor, uint32_t buffer_dtor,
                 uint32_t set_callbacks, uint32_t clear_callbacks) {
    rva_make_noise = make_noise; rva_render = render; rva_buffer_ctor = buffer_ctor; rva_buffer_dtor = buffer_dtor;
    rva_set_callbacks = set_callbacks; rva_clear_callbacks = clear_callbacks;
}

/* The host's memory callbacks, as the plug-in calls them: slot 1 allocate(size) -> handle, slot 2 lock(handle) ->
   address, slot 3 unlock(handle), slot 4 free(handle). Other slots stop the program. */
static long mem_counts[4];
static void *last_block;
static int64_t last_block_size;
static MSABI void *mem_alloc(void *self, int32_t size) {
    (void)self; ++mem_counts[0];
    last_block_size = size;
    return last_block = calloc(1, size > 0 ? (size_t)size : 1);
}
static MSABI void *mem_lock(void *self, void *h) { (void)self; ++mem_counts[1]; return h; }
static MSABI void mem_unlock(void *self, void *h) { (void)self; (void)h; ++mem_counts[2]; }
static MSABI void mem_free(void *self, void *h) { (void)self; ++mem_counts[3]; free(h); }
void ag_mem_counts(long *out) { memcpy(out, mem_counts, sizeof mem_counts); }

/* Returns 0, or 1 if the node's function table does not hold NoiseNode::render, or 2 if the buffer the plug-in
   allocated is not the size of the rectangle in this format. */
int ag_noise_buffer(int32_t x0, int32_t y0, int width, int height, int gaussian, int32_t node_seed, float gain,
                    float offset, float *out) {
    static void *callback_table[16];
    static void *callbacks_object[2];
    static _Alignas(16) uint8_t scope[0x200];
    for (int i = 0; i < 16; ++i) callback_table[i] = (void *)hook_trap;
    callback_table[1] = (void *)mem_alloc;
    callback_table[2] = (void *)mem_lock;
    callback_table[3] = (void *)mem_unlock;
    callback_table[4] = (void *)mem_free;
    callbacks_object[0] = callback_table;
    memset(scope, 0, sizeof scope);
    ((set_callbacks_fn)(image + rva_set_callbacks))(scope, callbacks_object);

    void *node = ((make_noise_fn)(image + rva_make_noise))(offset, gain, (uint8_t)(gaussian != 0), node_seed);
    void **node_table = *(void ***)node;
    int status = 0;
    if ((uint8_t *)node_table[4] != image + rva_render) {
        status = 1;
    } else {
        /* the format block: bytes per pixel, bytes per value, values per pixel, colour values, alpha position (-1:
           none), format (2: 32-bit float), full scale (1.0), four unused words, then 1, as in the plug-in's own
           format tables (0x433268, 0x4332a0) after AddAlphaNode::render (0x41d8b7-0x41d8ce) and the float
           conversion (0x421713-0x421730) have changed them */
        int32_t format[14] = {12, 4, 3, 3, -1, 2, 0, 0, 0, 0, 0, 0, 1, 0};
        float full_scale = 1.0f;
        memcpy(&format[6], &full_scale, 4);
        int32_t rect[5] = {x0, y0, x0 + width, y0 + height, 0};
        _Alignas(16) uint8_t buffer[0x100];
        memset(buffer, 0, sizeof buffer);
        ((buffer_ctor_fn)(image + rva_buffer_ctor))(buffer, format, rect);
        if (last_block_size != (int64_t)width * height * 12) {
            status = 2;
        } else {
            ((render_fn)node_table[4])(node, buffer, rect);
            memcpy(out, last_block, (size_t)width * height * 12);
        }
        ((buffer_dtor_fn)(image + rva_buffer_dtor))(buffer);
    }
    ((delete_fn)node_table[0])(node, 1);
    ((clear_callbacks_fn)(image + rva_clear_callbacks))();
    return status;
}
