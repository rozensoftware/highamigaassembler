/*
 * HAS Musashi runner — batch PASS/FAIL + interactive JSON-lines debug daemon.
 *
 * Batch (default):
 *   has-musashi-runner prog.bin [--cpu 68000|68020] [--cycles N] ...
 *
 * Debug daemon:
 *   has-musashi-runner prog.bin --debug [--symbols map.json] ...
 *   stdin/stdout: one JSON object per line (requests/responses/events).
 */

#include <ctype.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "m68k.h"

#define MEM_SIZE (2u * 1024u * 1024u)
#define DEFAULT_LOAD_ADDR 0x00010000u
#define DEFAULT_ENTRY_ADDR 0x00010000u
#define DEFAULT_STACK_ADDR 0x00003ff0u
#define DEFAULT_CYCLE_BUDGET 4000000u
#define DEFAULT_SLICE 20000u

#define MMIO_FAIL_ADDR 0x00100000u
#define MMIO_PASS_ADDR 0x00100004u
#define MMIO_STDOUT_ADDR 0x00100014u

#define MAX_BREAKPOINTS 64
#define MAX_SYMBOLS 4096
#define MAX_LINE 8192
#define MAX_NAME 128

static uint8_t g_mem[MEM_SIZE];
static uint32_t g_pass_count = 0;
static uint32_t g_fail_count = 0;
static int g_debug_mode = 0;
static int g_cpu_type = M68K_CPU_TYPE_68000;
static unsigned g_load_addr = DEFAULT_LOAD_ADDR;
static unsigned g_entry_addr = DEFAULT_ENTRY_ADDR;
static unsigned g_stack_addr = DEFAULT_STACK_ADDR;
static unsigned g_cycle_budget = DEFAULT_CYCLE_BUDGET;
static unsigned g_slice_cycles = DEFAULT_SLICE;
static unsigned g_cycles_executed = 0;
static size_t g_program_size = 0;

static unsigned g_breakpoints[MAX_BREAKPOINTS];
static int g_breakpoint_count = 0;

static unsigned g_ignore_break_pc = 0;
static int g_have_ignore_break = 0;
static int g_step_remaining = 0; /* >0: stop after N instructions via hook */
static int g_hit_breakpoint = 0;
static unsigned g_hit_breakpoint_pc = 0;
static int g_stop_reason = 0; /* 0 none, 1 step, 2 break, 3 pass, 4 fail, 5 budget */

typedef struct {
    char name[MAX_NAME];
    unsigned addr;
} Symbol;

static Symbol g_symbols[MAX_SYMBOLS];
static int g_symbol_count = 0;

static uint32_t read_be16(const uint8_t* mem, uint32_t addr) {
    return ((uint32_t)mem[addr] << 8) | (uint32_t)mem[addr + 1];
}

static uint32_t read_be32(const uint8_t* mem, uint32_t addr) {
    return ((uint32_t)mem[addr] << 24) |
           ((uint32_t)mem[addr + 1] << 16) |
           ((uint32_t)mem[addr + 2] << 8) |
           (uint32_t)mem[addr + 3];
}

static void write_be16(uint8_t* mem, uint32_t addr, uint32_t value) {
    mem[addr] = (uint8_t)((value >> 8) & 0xffu);
    mem[addr + 1] = (uint8_t)(value & 0xffu);
}

static void write_be32(uint8_t* mem, uint32_t addr, uint32_t value) {
    mem[addr] = (uint8_t)((value >> 24) & 0xffu);
    mem[addr + 1] = (uint8_t)((value >> 16) & 0xffu);
    mem[addr + 2] = (uint8_t)((value >> 8) & 0xffu);
    mem[addr + 3] = (uint8_t)(value & 0xffu);
}

unsigned int m68k_read_disassembler_16(unsigned int address) {
    if (address + 1u >= MEM_SIZE) {
        return 0;
    }
    return read_be16(g_mem, address);
}

unsigned int m68k_read_disassembler_32(unsigned int address) {
    if (address + 3u >= MEM_SIZE) {
        return 0;
    }
    return read_be32(g_mem, address);
}

unsigned int m68k_read_memory_8(unsigned int address) {
    if (address >= MEM_SIZE) {
        m68k_pulse_bus_error();
        return 0;
    }
    return g_mem[address];
}

unsigned int m68k_read_memory_16(unsigned int address) {
    if (address + 1u >= MEM_SIZE) {
        m68k_pulse_bus_error();
        return 0;
    }
    return read_be16(g_mem, address);
}

unsigned int m68k_read_memory_32(unsigned int address) {
    if (address + 3u >= MEM_SIZE) {
        m68k_pulse_bus_error();
        return 0;
    }
    return read_be32(g_mem, address);
}

static void handle_mmio_write(unsigned int address, unsigned int value, unsigned int size_bits) {
    (void)size_bits;
    if (address == MMIO_FAIL_ADDR) {
        g_fail_count++;
        g_stop_reason = 4;
        m68k_end_timeslice();
        return;
    }
    if (address == MMIO_PASS_ADDR) {
        g_pass_count++;
        g_stop_reason = 3;
        m68k_end_timeslice();
        return;
    }
    if (address == MMIO_STDOUT_ADDR) {
        if (g_debug_mode) {
            /* Keep stdout clean for JSON; mirror guest stdout as an event. */
            printf("{\"event\":\"stdout\",\"byte\":%u}\n", (unsigned)(value & 0xffu));
            fflush(stdout);
        } else {
            putchar((int)(value & 0xffu));
            fflush(stdout);
        }
        return;
    }
}

void m68k_write_memory_8(unsigned int address, unsigned int value) {
    if (address == MMIO_FAIL_ADDR || address == MMIO_PASS_ADDR || address == MMIO_STDOUT_ADDR) {
        handle_mmio_write(address, value, 8u);
        return;
    }
    if (address >= MEM_SIZE) {
        m68k_pulse_bus_error();
        return;
    }
    g_mem[address] = (uint8_t)(value & 0xffu);
}

void m68k_write_memory_16(unsigned int address, unsigned int value) {
    if (address == MMIO_FAIL_ADDR || address == MMIO_PASS_ADDR || address == MMIO_STDOUT_ADDR) {
        handle_mmio_write(address, value, 16u);
        return;
    }
    if (address + 1u >= MEM_SIZE) {
        m68k_pulse_bus_error();
        return;
    }
    write_be16(g_mem, address, value);
}

void m68k_write_memory_32(unsigned int address, unsigned int value) {
    if (address == MMIO_FAIL_ADDR || address == MMIO_PASS_ADDR || address == MMIO_STDOUT_ADDR) {
        handle_mmio_write(address, value, 32u);
        return;
    }
    if (address + 3u >= MEM_SIZE) {
        m68k_pulse_bus_error();
        return;
    }
    write_be32(g_mem, address, value);
}

static int breakpoint_index(unsigned pc) {
    for (int i = 0; i < g_breakpoint_count; i++) {
        if (g_breakpoints[i] == pc) {
            return i;
        }
    }
    return -1;
}

static int breakpoint_add(unsigned pc) {
    if (breakpoint_index(pc) >= 0) {
        return 0;
    }
    if (g_breakpoint_count >= MAX_BREAKPOINTS) {
        return -1;
    }
    g_breakpoints[g_breakpoint_count++] = pc;
    return 1;
}

static int breakpoint_remove(unsigned pc) {
    int idx = breakpoint_index(pc);
    if (idx < 0) {
        return 0;
    }
    g_breakpoints[idx] = g_breakpoints[g_breakpoint_count - 1];
    g_breakpoint_count--;
    return 1;
}

static void instr_hook(unsigned int pc) {
    if (g_have_ignore_break && pc == g_ignore_break_pc) {
        g_have_ignore_break = 0;
    } else if (breakpoint_index(pc) >= 0) {
        g_hit_breakpoint = 1;
        g_hit_breakpoint_pc = pc;
        g_stop_reason = 2;
        m68k_end_timeslice();
        return;
    }

    if (g_step_remaining > 0) {
        g_step_remaining--;
        if (g_step_remaining == 0) {
            g_stop_reason = 1;
            m68k_end_timeslice();
        }
    }
}

static unsigned parse_u32(const char* text, unsigned fallback) {
    char* end = NULL;
    unsigned long val = strtoul(text, &end, 0);
    if (end == text || *end != '\0') {
        return fallback;
    }
    if (val > 0xffffffffUL) {
        return fallback;
    }
    return (unsigned)val;
}

static int parse_cpu_type(const char* text) {
    if (strcmp(text, "68000") == 0) return M68K_CPU_TYPE_68000;
    if (strcmp(text, "68010") == 0) return M68K_CPU_TYPE_68010;
    if (strcmp(text, "68EC020") == 0) return M68K_CPU_TYPE_68EC020;
    if (strcmp(text, "68020") == 0) return M68K_CPU_TYPE_68020;
    return M68K_CPU_TYPE_68000;
}

static const char* cpu_type_name(int cpu_type) {
    switch (cpu_type) {
        case M68K_CPU_TYPE_68010: return "68010";
        case M68K_CPU_TYPE_68EC020: return "68EC020";
        case M68K_CPU_TYPE_68020: return "68020";
        default: return "68000";
    }
}

static const char* stop_reason_name(int reason) {
    switch (reason) {
        case 1: return "step";
        case 2: return "breakpoint";
        case 3: return "pass";
        case 4: return "fail";
        case 5: return "budget";
        default: return "none";
    }
}

static void json_escape(const char* in, char* out, size_t out_sz) {
    size_t j = 0;
    for (size_t i = 0; in[i] != '\0' && j + 2 < out_sz; i++) {
        unsigned char c = (unsigned char)in[i];
        if (c == '"' || c == '\\') {
            if (j + 3 >= out_sz) break;
            out[j++] = '\\';
            out[j++] = (char)c;
        } else if (c < 0x20) {
            if (j + 7 >= out_sz) break;
            j += (size_t)snprintf(out + j, out_sz - j, "\\u%04x", c);
        } else {
            out[j++] = (char)c;
        }
    }
    out[j] = '\0';
}

/* Minimal JSON field extractors for flat request objects. */
static const char* find_key(const char* line, const char* key) {
    char pattern[160];
    snprintf(pattern, sizeof(pattern), "\"%s\"", key);
    const char* p = strstr(line, pattern);
    if (!p) return NULL;
    p += strlen(pattern);
    while (*p && (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n')) p++;
    if (*p != ':') return NULL;
    p++;
    while (*p && (*p == ' ' || *p == '\t')) p++;
    return p;
}

static int json_get_string(const char* line, const char* key, char* out, size_t out_sz) {
    const char* p = find_key(line, key);
    if (!p || *p != '"') return 0;
    p++;
    size_t j = 0;
    while (*p && *p != '"' && j + 1 < out_sz) {
        if (*p == '\\' && p[1]) {
            p++;
            out[j++] = *p++;
        } else {
            out[j++] = *p++;
        }
    }
    out[j] = '\0';
    return 1;
}

static int json_get_u32(const char* line, const char* key, unsigned* out) {
    const char* p = find_key(line, key);
    if (!p) return 0;
    char* end = NULL;
    unsigned long val = strtoul(p, &end, 0);
    if (end == p) return 0;
    *out = (unsigned)val;
    return 1;
}

static int json_get_int(const char* line, const char* key, int* out) {
    unsigned u = 0;
    if (!json_get_u32(line, key, &u)) return 0;
    *out = (int)u;
    return 1;
}

static int hex_nibble(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static int parse_hex_bytes(const char* hex, uint8_t* out, size_t max_out, size_t* n_out) {
    size_t n = 0;
    const char* p = hex;
    while (*p) {
        while (*p == ' ' || *p == '\t') p++;
        if (!*p) break;
        int hi = hex_nibble(*p++);
        if (hi < 0 || !*p) return 0;
        int lo = hex_nibble(*p++);
        if (lo < 0) return 0;
        if (n >= max_out) return 0;
        out[n++] = (uint8_t)((hi << 4) | lo);
    }
    *n_out = n;
    return 1;
}

static int symbol_find(const char* name, unsigned* addr_out) {
    for (int i = 0; i < g_symbol_count; i++) {
        if (strcmp(g_symbols[i].name, name) == 0) {
            *addr_out = g_symbols[i].addr;
            return 1;
        }
    }
    return 0;
}

static int symbol_add(const char* name, unsigned addr) {
    if (!name || !name[0] || g_symbol_count >= MAX_SYMBOLS) return 0;
    for (int i = 0; i < g_symbol_count; i++) {
        if (strcmp(g_symbols[i].name, name) == 0) {
            g_symbols[i].addr = addr;
            return 1;
        }
    }
    snprintf(g_symbols[g_symbol_count].name, MAX_NAME, "%s", name);
    g_symbols[g_symbol_count].addr = addr;
    g_symbol_count++;
    return 1;
}

/* Load a simple JSON symbols file produced by emit_musashi_symbols.py */
static int load_symbols_file(const char* path) {
    FILE* f = fopen(path, "rb");
    if (!f) return 0;
    fseek(f, 0, SEEK_END);
    long sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (sz < 0 || sz > 8 * 1024 * 1024) {
        fclose(f);
        return 0;
    }
    char* buf = (char*)malloc((size_t)sz + 1);
    if (!buf) {
        fclose(f);
        return 0;
    }
    size_t nread = fread(buf, 1, (size_t)sz, f);
    fclose(f);
    buf[nread] = '\0';

    /* Optional top-level load override */
    unsigned load = 0;
    if (json_get_u32(buf, "load", &load)) {
        g_load_addr = load;
    }
    unsigned entry = 0;
    if (json_get_u32(buf, "entry", &entry)) {
        g_entry_addr = entry;
    }

    g_symbol_count = 0;
    const char* p = buf;
    while ((p = strstr(p, "\"name\"")) != NULL) {
        char name[MAX_NAME];
        unsigned addr = 0;
        if (!json_get_string(p, "name", name, sizeof(name))) {
            p += 6;
            continue;
        }
        if (!json_get_u32(p, "addr", &addr)) {
            p += 6;
            continue;
        }
        symbol_add(name, addr);
        p += 6;
    }
    free(buf);
    return 1;
}

static void cpu_reset_state(void) {
    write_be32(g_mem, 0u, g_stack_addr);
    write_be32(g_mem, 4u, g_entry_addr);
    g_pass_count = 0;
    g_fail_count = 0;
    g_cycles_executed = 0;
    g_hit_breakpoint = 0;
    g_stop_reason = 0;
    g_step_remaining = 0;
    g_have_ignore_break = 0;

    m68k_pulse_reset();
    m68k_set_reg(M68K_REG_SP, g_stack_addr);
    m68k_set_reg(M68K_REG_PC, g_entry_addr);
}

static int load_program(const char* path) {
    FILE* f = fopen(path, "rb");
    if (!f) {
        perror("open");
        return 0;
    }
    memset(g_mem, 0, sizeof(g_mem));
    if (g_load_addr >= MEM_SIZE) {
        fprintf(stderr, "Load address out of range: 0x%08x\n", g_load_addr);
        fclose(f);
        return 0;
    }
    size_t max_bytes = MEM_SIZE - g_load_addr;
    size_t nread = fread(&g_mem[g_load_addr], 1, max_bytes, f);
    int truncated = 0;
    if (nread == max_bytes) {
        int probe = fgetc(f);
        if (probe != EOF) truncated = 1;
    }
    fclose(f);
    if (nread == 0) {
        fprintf(stderr, "No program bytes loaded from %s\n", path);
        return 0;
    }
    if (truncated) {
        fprintf(stderr, "Program too large for memory map: %s\n", path);
        return 0;
    }
    g_program_size = nread;
    return 1;
}

static void emit_regs_json(char* buf, size_t buf_sz) {
    snprintf(
        buf,
        buf_sz,
        "{"
        "\"d0\":%u,\"d1\":%u,\"d2\":%u,\"d3\":%u,\"d4\":%u,\"d5\":%u,\"d6\":%u,\"d7\":%u,"
        "\"a0\":%u,\"a1\":%u,\"a2\":%u,\"a3\":%u,\"a4\":%u,\"a5\":%u,\"a6\":%u,\"sp\":%u,"
        "\"pc\":%u,\"sr\":%u"
        "}",
        m68k_get_reg(NULL, M68K_REG_D0),
        m68k_get_reg(NULL, M68K_REG_D1),
        m68k_get_reg(NULL, M68K_REG_D2),
        m68k_get_reg(NULL, M68K_REG_D3),
        m68k_get_reg(NULL, M68K_REG_D4),
        m68k_get_reg(NULL, M68K_REG_D5),
        m68k_get_reg(NULL, M68K_REG_D6),
        m68k_get_reg(NULL, M68K_REG_D7),
        m68k_get_reg(NULL, M68K_REG_A0),
        m68k_get_reg(NULL, M68K_REG_A1),
        m68k_get_reg(NULL, M68K_REG_A2),
        m68k_get_reg(NULL, M68K_REG_A3),
        m68k_get_reg(NULL, M68K_REG_A4),
        m68k_get_reg(NULL, M68K_REG_A5),
        m68k_get_reg(NULL, M68K_REG_A6),
        m68k_get_reg(NULL, M68K_REG_SP),
        m68k_get_reg(NULL, M68K_REG_PC),
        m68k_get_reg(NULL, M68K_REG_SR)
    );
}

static void reply_ok(int id, const char* result_json) {
    if (id >= 0) {
        printf("{\"id\":%d,\"ok\":true,\"result\":%s}\n", id, result_json ? result_json : "null");
    } else {
        printf("{\"ok\":true,\"result\":%s}\n", result_json ? result_json : "null");
    }
    fflush(stdout);
}

static void reply_err(int id, const char* msg) {
    char esc[512];
    json_escape(msg, esc, sizeof(esc));
    if (id >= 0) {
        printf("{\"id\":%d,\"ok\":false,\"error\":\"%s\"}\n", id, esc);
    } else {
        printf("{\"ok\":false,\"error\":\"%s\"}\n", esc);
    }
    fflush(stdout);
}

static void emit_stopped_event(void) {
    char regs[512];
    emit_regs_json(regs, sizeof(regs));
    printf(
        "{\"event\":\"stopped\",\"reason\":\"%s\",\"pc\":%u,\"pass\":%u,\"fail\":%u,\"cycles\":%u,\"regs\":%s}\n",
        stop_reason_name(g_stop_reason),
        m68k_get_reg(NULL, M68K_REG_PC),
        g_pass_count,
        g_fail_count,
        g_cycles_executed,
        regs
    );
    fflush(stdout);
}

static void run_until_stop(int step_count) {
    g_stop_reason = 0;
    g_hit_breakpoint = 0;
    g_step_remaining = step_count; /* 0 = no step limit */

    unsigned pc = m68k_get_reg(NULL, M68K_REG_PC);
    if (breakpoint_index(pc) >= 0) {
        g_ignore_break_pc = pc;
        g_have_ignore_break = 1;
    }

    while (g_cycles_executed < g_cycle_budget &&
           g_pass_count == 0 &&
           g_fail_count == 0 &&
           g_stop_reason == 0) {
        unsigned remaining = g_cycle_budget - g_cycles_executed;
        unsigned chunk = remaining < g_slice_cycles ? remaining : g_slice_cycles;
        if (step_count > 0) {
            /* Give enough cycles for a few instructions; hook ends the slice. */
            chunk = chunk < 20000u ? chunk : 20000u;
        }
        int ran = m68k_execute((int)chunk);
        if (ran <= 0) {
            break;
        }
        g_cycles_executed += (unsigned)ran;
        if (g_stop_reason != 0) {
            break;
        }
    }

    if (g_stop_reason == 0) {
        if (g_pass_count > 0) g_stop_reason = 3;
        else if (g_fail_count > 0) g_stop_reason = 4;
        else if (g_cycles_executed >= g_cycle_budget) g_stop_reason = 5;
    }
}

static m68k_register_t parse_reg_name(const char* name) {
    if (!name) return (m68k_register_t)-1;
    if (strcmp(name, "d0") == 0) return M68K_REG_D0;
    if (strcmp(name, "d1") == 0) return M68K_REG_D1;
    if (strcmp(name, "d2") == 0) return M68K_REG_D2;
    if (strcmp(name, "d3") == 0) return M68K_REG_D3;
    if (strcmp(name, "d4") == 0) return M68K_REG_D4;
    if (strcmp(name, "d5") == 0) return M68K_REG_D5;
    if (strcmp(name, "d6") == 0) return M68K_REG_D6;
    if (strcmp(name, "d7") == 0) return M68K_REG_D7;
    if (strcmp(name, "a0") == 0) return M68K_REG_A0;
    if (strcmp(name, "a1") == 0) return M68K_REG_A1;
    if (strcmp(name, "a2") == 0) return M68K_REG_A2;
    if (strcmp(name, "a3") == 0) return M68K_REG_A3;
    if (strcmp(name, "a4") == 0) return M68K_REG_A4;
    if (strcmp(name, "a5") == 0) return M68K_REG_A5;
    if (strcmp(name, "a6") == 0) return M68K_REG_A6;
    if (strcmp(name, "sp") == 0 || strcmp(name, "a7") == 0) return M68K_REG_SP;
    if (strcmp(name, "pc") == 0) return M68K_REG_PC;
    if (strcmp(name, "sr") == 0) return M68K_REG_SR;
    return (m68k_register_t)-1;
}

static void handle_debug_command(const char* line) {
    int id = -1;
    json_get_int(line, "id", &id);

    char cmd[64];
    if (!json_get_string(line, "cmd", cmd, sizeof(cmd))) {
        reply_err(id, "missing cmd");
        return;
    }

    if (strcmp(cmd, "status") == 0 || strcmp(cmd, "regs") == 0 || strcmp(cmd, "regs_get") == 0) {
        char regs[512];
        char result[768];
        emit_regs_json(regs, sizeof(regs));
        snprintf(
            result,
            sizeof(result),
            "{\"state\":\"stopped\",\"reason\":\"%s\",\"pc\":%u,\"pass\":%u,\"fail\":%u,"
            "\"cycles\":%u,\"load\":%u,\"entry\":%u,\"stack\":%u,\"cpu\":\"%s\","
            "\"program_size\":%zu,\"regs\":%s}",
            stop_reason_name(g_stop_reason),
            m68k_get_reg(NULL, M68K_REG_PC),
            g_pass_count,
            g_fail_count,
            g_cycles_executed,
            g_load_addr,
            g_entry_addr,
            g_stack_addr,
            cpu_type_name(g_cpu_type),
            g_program_size,
            regs
        );
        reply_ok(id, result);
        return;
    }

    if (strcmp(cmd, "step") == 0) {
        unsigned count = 1;
        json_get_u32(line, "count", &count);
        if (count == 0) count = 1;
        if (count > 1000) count = 1000;
        run_until_stop((int)count);
        emit_stopped_event();
        char regs[512];
        char result[640];
        emit_regs_json(regs, sizeof(regs));
        snprintf(
            result,
            sizeof(result),
            "{\"reason\":\"%s\",\"pc\":%u,\"pass\":%u,\"fail\":%u,\"cycles\":%u,\"regs\":%s}",
            stop_reason_name(g_stop_reason),
            m68k_get_reg(NULL, M68K_REG_PC),
            g_pass_count,
            g_fail_count,
            g_cycles_executed,
            regs
        );
        reply_ok(id, result);
        return;
    }

    if (strcmp(cmd, "continue") == 0 || strcmp(cmd, "cont") == 0) {
        run_until_stop(0);
        emit_stopped_event();
        char regs[512];
        char result[640];
        emit_regs_json(regs, sizeof(regs));
        snprintf(
            result,
            sizeof(result),
            "{\"reason\":\"%s\",\"pc\":%u,\"pass\":%u,\"fail\":%u,\"cycles\":%u,\"regs\":%s}",
            stop_reason_name(g_stop_reason),
            m68k_get_reg(NULL, M68K_REG_PC),
            g_pass_count,
            g_fail_count,
            g_cycles_executed,
            regs
        );
        reply_ok(id, result);
        return;
    }

    if (strcmp(cmd, "break_add") == 0 || strcmp(cmd, "break") == 0) {
        unsigned addr = 0;
        char label[MAX_NAME];
        if (json_get_string(line, "label", label, sizeof(label))) {
            if (!symbol_find(label, &addr)) {
                reply_err(id, "unknown label");
                return;
            }
        } else if (!json_get_u32(line, "addr", &addr)) {
            reply_err(id, "addr or label required");
            return;
        }
        int rc = breakpoint_add(addr);
        if (rc < 0) {
            reply_err(id, "breakpoint table full");
            return;
        }
        char result[128];
        snprintf(result, sizeof(result), "{\"addr\":%u,\"added\":%s}", addr, rc ? "true" : "false");
        reply_ok(id, result);
        return;
    }

    if (strcmp(cmd, "break_remove") == 0) {
        unsigned addr = 0;
        char label[MAX_NAME];
        if (json_get_string(line, "label", label, sizeof(label))) {
            if (!symbol_find(label, &addr)) {
                reply_err(id, "unknown label");
                return;
            }
        } else if (!json_get_u32(line, "addr", &addr)) {
            reply_err(id, "addr or label required");
            return;
        }
        int removed = breakpoint_remove(addr);
        char result[96];
        snprintf(result, sizeof(result), "{\"addr\":%u,\"removed\":%s}", addr, removed ? "true" : "false");
        reply_ok(id, result);
        return;
    }

    if (strcmp(cmd, "break_list") == 0) {
        char result[2048];
        size_t pos = 0;
        pos += (size_t)snprintf(result + pos, sizeof(result) - pos, "{\"breakpoints\":[");
        for (int i = 0; i < g_breakpoint_count; i++) {
            pos += (size_t)snprintf(
                result + pos,
                sizeof(result) - pos,
                "%s%u",
                i ? "," : "",
                g_breakpoints[i]
            );
        }
        snprintf(result + pos, sizeof(result) - pos, "]}");
        reply_ok(id, result);
        return;
    }

    if (strcmp(cmd, "mem_read") == 0) {
        unsigned addr = 0;
        unsigned length = 16;
        if (!json_get_u32(line, "addr", &addr)) {
            reply_err(id, "addr required");
            return;
        }
        json_get_u32(line, "length", &length);
        if (length == 0) length = 1;
        if (length > 1024) length = 1024;
        if (addr >= MEM_SIZE || addr + length > MEM_SIZE) {
            reply_err(id, "address out of range");
            return;
        }
        char hex[(1024 * 2) + 1];
        for (unsigned i = 0; i < length; i++) {
            sprintf(hex + i * 2, "%02x", g_mem[addr + i]);
        }
        hex[length * 2] = '\0';
        char result[2200];
        snprintf(result, sizeof(result), "{\"addr\":%u,\"length\":%u,\"data\":\"%s\"}", addr, length, hex);
        reply_ok(id, result);
        return;
    }

    if (strcmp(cmd, "mem_write") == 0) {
        unsigned addr = 0;
        char data[2048 + 1];
        if (!json_get_u32(line, "addr", &addr)) {
            reply_err(id, "addr required");
            return;
        }
        if (!json_get_string(line, "data", data, sizeof(data))) {
            reply_err(id, "data hex required");
            return;
        }
        uint8_t bytes[1024];
        size_t n = 0;
        if (!parse_hex_bytes(data, bytes, sizeof(bytes), &n) || n == 0) {
            reply_err(id, "invalid hex data");
            return;
        }
        if (addr >= MEM_SIZE || addr + n > MEM_SIZE) {
            reply_err(id, "address out of range");
            return;
        }
        memcpy(&g_mem[addr], bytes, n);
        char result[96];
        snprintf(result, sizeof(result), "{\"addr\":%u,\"length\":%zu}", addr, n);
        reply_ok(id, result);
        return;
    }

    if (strcmp(cmd, "disasm") == 0) {
        unsigned addr = m68k_get_reg(NULL, M68K_REG_PC);
        unsigned count = 8;
        json_get_u32(line, "addr", &addr);
        json_get_u32(line, "count", &count);
        if (count == 0) count = 1;
        if (count > 64) count = 64;

        char result[8192];
        size_t pos = 0;
        pos += (size_t)snprintf(result + pos, sizeof(result) - pos, "{\"lines\":[");
        unsigned pc = addr;
        for (unsigned i = 0; i < count; i++) {
            char text[256];
            char esc[320];
            unsigned size = m68k_disassemble(text, pc, (unsigned)g_cpu_type);
            if (size == 0) size = 2;
            json_escape(text, esc, sizeof(esc));
            pos += (size_t)snprintf(
                result + pos,
                sizeof(result) - pos,
                "%s{\"addr\":%u,\"size\":%u,\"text\":\"%s\"}",
                i ? "," : "",
                pc,
                size,
                esc
            );
            if (pos + 64 >= sizeof(result)) break;
            pc += size;
        }
        snprintf(result + pos, sizeof(result) - pos, "]}");
        reply_ok(id, result);
        return;
    }

    if (strcmp(cmd, "symbols") == 0 || strcmp(cmd, "symbols_list") == 0) {
        char result[65536];
        size_t pos = 0;
        pos += (size_t)snprintf(result + pos, sizeof(result) - pos, "{\"symbols\":[");
        for (int i = 0; i < g_symbol_count; i++) {
            char esc[MAX_NAME * 2];
            json_escape(g_symbols[i].name, esc, sizeof(esc));
            pos += (size_t)snprintf(
                result + pos,
                sizeof(result) - pos,
                "%s{\"name\":\"%s\",\"addr\":%u}",
                i ? "," : "",
                esc,
                g_symbols[i].addr
            );
            if (pos + 128 >= sizeof(result)) break;
        }
        snprintf(result + pos, sizeof(result) - pos, "]}");
        reply_ok(id, result);
        return;
    }

    if (strcmp(cmd, "symbols_load") == 0) {
        char path[1024];
        if (!json_get_string(line, "path", path, sizeof(path))) {
            reply_err(id, "path required");
            return;
        }
        if (!load_symbols_file(path)) {
            reply_err(id, "failed to load symbols");
            return;
        }
        char result[64];
        snprintf(result, sizeof(result), "{\"count\":%d}", g_symbol_count);
        reply_ok(id, result);
        return;
    }

    if (strcmp(cmd, "regs_set") == 0) {
        char name[32];
        unsigned value = 0;
        if (!json_get_string(line, "name", name, sizeof(name)) || !json_get_u32(line, "value", &value)) {
            reply_err(id, "name and value required");
            return;
        }
        m68k_register_t reg = parse_reg_name(name);
        if ((int)reg < 0) {
            reply_err(id, "unknown register");
            return;
        }
        m68k_set_reg(reg, value);
        reply_ok(id, "{\"ok\":true}");
        return;
    }

    if (strcmp(cmd, "reset") == 0) {
        /* Reload program image from memory already loaded; just reset CPU. */
        cpu_reset_state();
        char regs[512];
        char result[640];
        emit_regs_json(regs, sizeof(regs));
        snprintf(result, sizeof(result), "{\"pc\":%u,\"regs\":%s}", m68k_get_reg(NULL, M68K_REG_PC), regs);
        reply_ok(id, result);
        return;
    }

    if (strcmp(cmd, "quit") == 0 || strcmp(cmd, "exit") == 0) {
        reply_ok(id, "{\"bye\":true}");
        exit(0);
    }

    reply_err(id, "unknown cmd");
}

static void debug_loop(void) {
    m68k_set_instr_hook_callback(instr_hook);
    printf(
        "{\"event\":\"ready\",\"cpu\":\"%s\",\"load\":%u,\"entry\":%u,\"stack\":%u,\"symbols\":%d}\n",
        cpu_type_name(g_cpu_type),
        g_load_addr,
        g_entry_addr,
        g_stack_addr,
        g_symbol_count
    );
    fflush(stdout);

    char line[MAX_LINE];
    while (fgets(line, sizeof(line), stdin)) {
        /* Trim */
        size_t n = strlen(line);
        while (n > 0 && (line[n - 1] == '\n' || line[n - 1] == '\r')) {
            line[--n] = '\0';
        }
        if (n == 0) continue;
        handle_debug_command(line);
    }
}

static void usage(const char* argv0) {
    fprintf(stderr,
        "Usage: %s <program.bin> [--entry <addr>] [--stack <addr>] [--load <addr>]\n"
        "       [--cycles <budget>] [--slice <cycles>] [--cpu <68000|68010|68EC020|68020>]\n"
        "       [--debug] [--symbols <map.json>]\n",
        argv0);
}

int main(int argc, char** argv) {
    const char* path = NULL;
    const char* symbols_path = NULL;

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--entry") == 0 && i + 1 < argc) {
            g_entry_addr = parse_u32(argv[++i], g_entry_addr);
        } else if (strcmp(argv[i], "--stack") == 0 && i + 1 < argc) {
            g_stack_addr = parse_u32(argv[++i], g_stack_addr);
        } else if (strcmp(argv[i], "--load") == 0 && i + 1 < argc) {
            g_load_addr = parse_u32(argv[++i], g_load_addr);
        } else if (strcmp(argv[i], "--cycles") == 0 && i + 1 < argc) {
            g_cycle_budget = parse_u32(argv[++i], g_cycle_budget);
        } else if (strcmp(argv[i], "--slice") == 0 && i + 1 < argc) {
            g_slice_cycles = parse_u32(argv[++i], g_slice_cycles);
        } else if (strcmp(argv[i], "--cpu") == 0 && i + 1 < argc) {
            g_cpu_type = parse_cpu_type(argv[++i]);
        } else if (strcmp(argv[i], "--debug") == 0) {
            g_debug_mode = 1;
        } else if (strcmp(argv[i], "--symbols") == 0 && i + 1 < argc) {
            symbols_path = argv[++i];
        } else if (argv[i][0] == '-') {
            usage(argv[0]);
            return 2;
        } else if (!path) {
            path = argv[i];
        } else {
            usage(argv[0]);
            return 2;
        }
    }

    if (!path) {
        usage(argv[0]);
        return 2;
    }

    if (symbols_path) {
        if (!load_symbols_file(symbols_path)) {
            fprintf(stderr, "Warning: failed to load symbols from %s\n", symbols_path);
        }
    }

    if (!load_program(path)) {
        return 2;
    }

    m68k_init();
    m68k_set_cpu_type(g_cpu_type);
    cpu_reset_state();

    if (g_debug_mode) {
        debug_loop();
        return 0;
    }

    unsigned executed = 0;
    while (executed < g_cycle_budget && g_pass_count == 0 && g_fail_count == 0) {
        unsigned remaining = g_cycle_budget - executed;
        unsigned chunk = remaining < g_slice_cycles ? remaining : g_slice_cycles;
        int ran = m68k_execute((int)chunk);
        if (ran <= 0) {
            break;
        }
        executed += (unsigned)ran;
    }

    fprintf(stderr, "musashi-runner: pass=%u fail=%u cycles=%u\n", g_pass_count, g_fail_count, executed);

    if (g_fail_count > 0) {
        return 1;
    }
    if (g_pass_count > 0) {
        return 0;
    }

    fprintf(stderr, "musashi-runner: no PASS/FAIL MMIO signal before cycle budget\n");
    return 3;
}
