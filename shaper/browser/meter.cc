// The Worker loads one face at a time. Save the original Wasm table before
// WAMR rewrites it in place. Use WAMR's own decode pass to find straight-line
// runs of instructions. No application, Lua bytecode or VM state is cached.
#include <cstdint>
#include <cstring>
#include <vector>
#include <emscripten.h>
#include <wasm_export.h>

using Bytes = std::vector<uint8_t>;
struct Run {
  unsigned offset, cost;
};
static Bytes table;
static std::vector<Run> runs;
static wasm_module_t loaded;
static const uint8_t *decoding;
static unsigned previous;
static bool split, supported;
static unsigned cached_pages;

extern "C" void meter_opcode(const uint8_t *pc, bool entry) {
  if (!decoding || !supported)
    return;
  // The verifier visits "end" twice for an if without an else.
  unsigned offset = uintptr_t(pc) - uintptr_t(decoding);
  if (offset == previous && *pc == 0x0b)
    return;
  if (offset <= previous || offset >= table.size() || table[offset] != *pc ||
      (!entry && runs.empty())) {
    supported = false;
    return;
  }
  previous = offset;
  if (entry || split)
    runs.push_back({offset, 0});
  ++runs.back().cost;
  // All control transfers in this profile, including else/end, loop,
  // catch and delegate. Each possible entry starts with its own charge.
  split = *pc <= 0x19;
  if (*pc == 0x3f || *pc == 0x40 || (*pc >= 0xd0 && *pc != 0xfc)) {
    supported = false; // no memory.size/grow, reference branches or extensions
  }
}

extern "C" wasm_module_t __real_wasm_runtime_load(uint8_t *, uint32_t, char *, uint32_t);
extern "C" wasm_module_t __wrap_wasm_runtime_load(uint8_t *data, uint32_t n,
                                                  char *error, uint32_t size) {
  if (n != table.size() || memcmp(data, table.data(), n)) {
    table.assign(data, data + n);
    runs.clear();
    cached_pages = 0;
    supported = true;
    previous = 0;
    decoding = data;
  }
  loaded = __real_wasm_runtime_load(data, n, error, size);
  decoding = nullptr;
  supported = supported && loaded && !runs.empty();
  // Only WAMR-checked HarfBuzz function signatures. In particular there
  // are no imported globals that could shift the index of the meter.
  for (int i = 0; supported && i < wasm_runtime_get_import_count(loaded); ++i) {
    wasm_import_t import;
    wasm_runtime_get_import_type(loaded, i, &import);
    supported = import.kind == WASM_IMPORT_EXPORT_KIND_FUNC && import.linked;
  }
  return loaded;
}

// Only section and body lengths are read here, after validation. The
// WebAssembly engine validates both the input and the instrumented module.
static unsigned read(const uint8_t *&p, const uint8_t *end) {
  unsigned value = 0;
  for (unsigned shift = 0; p < end && shift < 32; shift += 7) {
    unsigned byte = *p++;
    value |= (byte & 127) << shift;
    if (byte < 128) return value;
  }
  return UINT32_MAX;
}

static void leb(Bytes &out, unsigned n, bool positive_signed = false) {
  while (n >= (positive_signed ? 64 : 128)) {
    out.push_back((n & 127) | 128);
    n >>= 7;
  }
  out.push_back(n);
}

static void append(Bytes &out, const Bytes &body) {
  leb(out, body.size());
  out.insert(out.end(), body.begin(), body.end());
}

static bool instrument(Bytes &out, unsigned pages) {
  const uint8_t *p = table.data(), *end = p + table.size();
  if (table.size() < 8) return false;
  out.assign(p, p + 8);
  p += 8;
  unsigned fuel = UINT32_MAX;
  auto run = runs.begin();
  bool fixed = false;
  while (p < end) {
    uint8_t section = *p++;
    out.push_back(section);
    unsigned size = read(p, end);
    if (size > end - p) return false;
    const uint8_t *next = p + size;
    Bytes body;
    if (section == 5) { // Mirror WAMR's fixed extent, including its host heap.
      if (read(p, next) != 1 || read(p, next) != 1) return false;
      unsigned min = read(p, next);
      if (read(p, next) != min || min > pages || p != next) return false;
      body = {1, 1};
      leb(body, pages);
      leb(body, pages);
      fixed = true;
    } else if (section == 6) {
      fuel = read(p, next);
      if (fuel > 127) return false;
      leb(body, fuel + 1);
      body.insert(body.end(), p, next);
      body.insert(body.end(), {0x7f, 1, 0x41, 0, 0x0b}); // private mutable i32
    } else if (section == 7) {
      if (fuel == UINT32_MAX) return false;
      leb(body, read(p, next) + 1);
      body.insert(body.end(), p, next);
      body.insert(body.end(), {4, 'f', 'u', 'e', 'l', 3, uint8_t(fuel)});
    } else if (section == 10) {
      unsigned count = read(p, next);
      leb(body, count);
      while (count--) {
        unsigned length = read(p, next);
        if (length > next - p) return false;
        const uint8_t *last = p + length;
        Bytes fn;
        while (run != runs.end() && run->offset < unsigned(last - table.data())) {
          const uint8_t *at = table.data() + run->offset;
          if (at < p) return false;
          fn.insert(fn.end(), p, at);
          p = at;
          // fuel -= cost; if (fuel < 0) unreachable. The trap cannot be
          // caught by the font's exception handlers. No branch depths change.
          uint8_t g = fuel;
          fn.insert(fn.end(), {0x23, g, 0x41});
          leb(fn, run->cost, true);
          fn.insert(fn.end(), {0x6b, 0x24, g, 0x23, g, 0x41, 0, 0x48,
                               0x04, 0x40, 0, 0x0b});
          ++run;
        }
        if (fn.empty()) return false;
        fn.insert(fn.end(), p, last);
        append(body, fn);
        p = last;
      }
      if (p != next) return false;
    } else {
      if (section == 8) return false;
      body.assign(p, next);
    }
    append(out, body);
    p = next;
  }
  return fixed && run == runs.end();
}

EM_JS(bool, compile_table, (const uint8_t *src, unsigned n, const uint8_t *code, unsigned length), {
  try {
    if (!WebAssembly.validate(HEAPU8.subarray(src, src + n))) return false;
    const compiled = new WebAssembly.Module(HEAPU8.subarray(code, code + length));
    if (WebAssembly.Module.imports(compiled).some(i => i.kind !== 'function' || i.module !== 'env'))
      return false;
    if (WebAssembly.Module.exports(compiled).some(i => i.kind === 'function' && i.name !== 'shape'))
      return false;
    Module.fontCode = compiled;
    return true;
  } catch {
    return false;
  }
});

bool prepare_table(wasm_module_t module, unsigned pages) {
  if (!supported || loaded != module) return false;
  if (pages && pages == cached_pages) return true;
  Bytes code;
  supported = instrument(code, pages) &&
              compile_table(table.data(), table.size(), code.data(), code.size());
  if (supported) cached_pages = pages;
  return supported;
}
