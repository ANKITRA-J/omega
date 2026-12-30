
// Append to chip.cpp at build time. Return the public outputs even during host frames.
extern "C" void observe_ui(const uint8_t* ui, uint32_t* result, int size) {
    for (int i = 0; i < size; ++i) result[i] = tick(ui[i]);
}
