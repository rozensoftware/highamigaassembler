#include <stdint.h>
#include "m68k.h"

#define MEMORY_SIZE 0x1000000u
#define CUSTOM 0xdff000u

uint8_t blit_test_memory[MEMORY_SIZE];
static unsigned int (*read_dma)(void);
static void (*write_custom)(unsigned int, unsigned int);

void blit_test_callbacks(unsigned int (*read)(void),
                         void (*write)(unsigned int, unsigned int)) {
    read_dma = read;
    write_custom = write;
}

unsigned int m68k_read_memory_8(unsigned int address) {
    address &= MEMORY_SIZE - 1;
    if (address == CUSTOM + 2)
        return read_dma() >> 8;
    if (address == CUSTOM + 3)
        return read_dma() & 255;
    return blit_test_memory[address];
}

unsigned int m68k_read_memory_16(unsigned int address) {
    if (address == CUSTOM + 2)
        return read_dma();
    return (m68k_read_memory_8(address) << 8) | m68k_read_memory_8(address + 1);
}

unsigned int m68k_read_memory_32(unsigned int address) {
    return (m68k_read_memory_16(address) << 16) | m68k_read_memory_16(address + 2);
}

unsigned int m68k_read_disassembler_16(unsigned int address) {
    return m68k_read_memory_16(address);
}

unsigned int m68k_read_disassembler_32(unsigned int address) {
    return m68k_read_memory_32(address);
}

void m68k_write_memory_8(unsigned int address, unsigned int value) {
    blit_test_memory[address & (MEMORY_SIZE - 1)] = value;
}

void m68k_write_memory_16(unsigned int address, unsigned int value) {
    m68k_write_memory_8(address, value >> 8);
    m68k_write_memory_8(address + 1, value);
    if (address >= CUSTOM && address < CUSTOM + 0x200)
        write_custom(address - CUSTOM, value & 65535);
}

void m68k_write_memory_32(unsigned int address, unsigned int value) {
    m68k_write_memory_16(address, value >> 16);
    m68k_write_memory_16(address + 2, value);
}

void blit_test_run(unsigned int cpu) {
    m68k_init();
    m68k_set_cpu_type(cpu == 68020 ? M68K_CPU_TYPE_68020 : M68K_CPU_TYPE_68000);
    m68k_pulse_reset();
    m68k_set_reg(M68K_REG_SR, 0x2700);
    for (int i = M68K_REG_D0; i <= M68K_REG_A6; ++i)
        m68k_set_reg((m68k_register_t)i, 0x11110000u + i * 0x102u);
    m68k_set_reg(M68K_REG_SP, 0x8000);
    m68k_set_reg(M68K_REG_PC, 0x10000);
    m68k_execute(10000000);
}

unsigned int blit_test_reg(int index) {
    return m68k_get_reg(0, (m68k_register_t)index);
}
