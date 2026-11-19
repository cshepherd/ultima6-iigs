/* lzw.c - the game's LZW decoder (decompress, src/game/osi_file.h).
 *
 * The format (GAME.PRG LZW_readCompressed, text+0x31468; the same as the
 * MS-DOS game's): a 4-byte length, low byte first, then codes read least
 * significant bit first, 9 bits wide growing to 12. Code $100 resets the
 * dictionary, $101 ends the data, new entries start at $102. Checked
 * against the host decoder (tools/u6/u6st.py lzw) by the self-test.
 *
 * Everything is 16-bit arithmetic: fcc does 32-bit work through helper
 * calls. A code spans at most 3 bytes, kept as a sliding window. */
#include "u6types.h"
#include "pfile.h"
#include "farmem.h"

#define LZ_CODES 4096

static u16 *lz_prefix;                  /* the code each entry extends */
static u8 *lz_suffix;                   /* and the byte it adds */
static u8 *lz_stack;                    /* a string, last byte first */

static int lz_fd;
static u16 lz_b0, lz_b1, lz_b2;         /* the window: 3 bytes of input */
static u16 lz_bit;                      /* bits of lz_b0 already used */
static u16 lz_width, lz_mask;

static u16 next_byte(void)
{
    int c = pf_getc(lz_fd);
    return c < 0 ? 0 : (u16)c;
}

static u16 next_code(void)
{
    u16 v = (lz_b0 | (lz_b1 << 8)) >> lz_bit;

    if (lz_bit)
        v |= lz_b2 << (16 - lz_bit);
    v &= lz_mask;
    lz_bit += lz_width;
    while (lz_bit >= 8) {
        lz_bit -= 8;
        lz_b0 = lz_b1;
        lz_b1 = lz_b2;
        lz_b2 = next_byte();
    }
    return v;
}

void *decompress(int handle, unsigned long offset, void *dest, unsigned work)
{
    u8 *out = (u8 *)dest;
    u8 head[4];
    u32 size;
    u16 code, prev, c, free_code, limit, sp, first, left_lo, left_hi;

    (void)work;
    if (lz_prefix == 0) {
        lz_prefix = (u16 *)far_alloc_once(LZ_CODES * 2);
        lz_suffix = (u8 *)far_alloc_once(LZ_CODES);
        lz_stack = (u8 *)far_alloc_once(LZ_CODES);
        if (lz_prefix == 0 || lz_suffix == 0 || lz_stack == 0)
            return 0;
    }
    if (handle < 0 || pf_seek(handle, (long)offset, PF_SEEK_SET) != 0
        || pf_read(handle, head, 4) != 4)
        return 0;
    size = (u32)head[0] | ((u32)head[1] << 8) | ((u32)head[2] << 16) | ((u32)head[3] << 24);
    left_lo = (u16)size;                /* bytes still to write, as two words */
    left_hi = (u16)(size >> 16);
    lz_fd = handle;
    lz_b0 = next_byte();
    lz_b1 = next_byte();
    lz_b2 = next_byte();
    lz_bit = 0;
    lz_width = 9;
    lz_mask = 0x1FF;
    free_code = 0x102;
    limit = 0x200;
    prev = 0;
    first = 0;
    for (;;) {
        code = next_code();
        if (code == 0x101)
            break;
        if (code == 0x100) {
            lz_width = 9;
            lz_mask = 0x1FF;
            free_code = 0x102;
            limit = 0x200;
            code = next_code();
            if (code > 0xFF)
                return 0;
            prev = code;
            first = code;
            sp = 0;
            lz_stack[sp++] = (u8)code;
        } else {
            /* The string for code, backwards onto the stack. A code not
             * in the dictionary yet can only be the next one: the last
             * string plus its own first byte. */
            sp = 0;
            c = code;
            if (code >= free_code) {
                if (code != free_code)
                    return 0;
                lz_stack[sp++] = (u8)first;
                c = prev;
            }
            while (c > 0xFF) {
                lz_stack[sp++] = lz_suffix[c];
                c = lz_prefix[c];
            }
            lz_stack[sp++] = (u8)c;
            first = c;
            if (free_code < LZ_CODES) {
                lz_prefix[free_code] = prev;
                lz_suffix[free_code] = (u8)first;
                free_code++;
                if (free_code >= limit && lz_width < 12) {
                    lz_width++;
                    lz_mask = (lz_mask << 1) | 1;
                    limit <<= 1;
                }
            }
            prev = code;
        }
        while (sp) {
            if (left_lo == 0) {
                if (left_hi == 0)
                    return dest;        /* (the length is reached: stop) */
                left_hi--;
            }
            left_lo--;
            *out++ = lz_stack[--sp];
        }
    }
    return dest;
}
