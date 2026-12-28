// SPDX-License-Identifier: Apache-2.0
// Batch driver. All interaction is through the ASIC ports, including program load.
#include "Vomega.h"
#include <cstdint>

namespace {
Vomega chip;
uint8_t outside;

uint32_t tick(uint8_t ui) {
    chip.ui_in = ui;
    chip.uio_in = (chip.uio_out & chip.uio_oe) | (outside & ~chip.uio_oe);
    chip.clk = 0;
    chip.eval();
    chip.clk = 1;
    chip.eval();
    return chip.uio_out | (chip.uio_oe << 8) | (chip.uo_out << 16);
}
}

extern "C" void omega_reset(uint8_t pads) {
    outside = pads;
    chip.ena = 1;
    chip.rst_n = 0;
    for (int i=0;i<5;++i) tick(1);
    chip.rst_n = 1;
    for (int i=0;i<6;++i) tick(1);
}

extern "C" uint64_t omega_frame(uint64_t word) {
    uint64_t reply = 0;
    for (int i=47;i>=0;--i) {
        const int m = ((word >> i) & 1) << 2;
        for (int n=0;n<3;++n) tick(m);
        reply = (reply<<1) | (chip.uo_out & 1);
        for (int n=0;n<3;++n) tick(m|2);
    }
    for (int n=0;n<3;++n) tick(0);
    for (int n=0;n<8;++n) tick(1);
    return reply;
}

// Stimuli are external pull levels when a pin is released. No analog contention.
extern "C" void omega_sample(const uint8_t* stimulus, uint32_t* result, int size) {
    for (int i=0;i<size;++i) {
        outside = stimulus[i];
        result[i] = tick(1);
    }
}
