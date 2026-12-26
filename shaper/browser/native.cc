// Browser execution backend for a single metered shape() call. HarfBuzz
// still loads and checks the table, creates the plan, owns the handles,
// limits host work and builds the output buffer. WAMR keeps the host heap.
// The font sees a fresh, separate WebAssembly.Memory, never the engine heap.
#include <emscripten.h>
#include "hb-wasm-api-list.hh"

bool prepare_table(wasm_module_t, unsigned);
extern "C" int font_instruction_limit(wasm_exec_env_t);
extern "C" unsigned font_import(wasm_exec_env_t, unsigned, unsigned, unsigned, unsigned);
extern "C" bool font_exception(wasm_exec_env_t);
extern "C" decltype(wasm_runtime_call_wasm_a) __wrap_wasm_runtime_call_wasm_a;

extern "C" EMSCRIPTEN_KEEPALIVE
unsigned font_import(wasm_exec_env_t env, unsigned id, unsigned a, unsigned b,
                     unsigned c) {
  using namespace hb::wasm;
  auto inst = wasm_runtime_get_module_inst(env);
  switch (id) {
  case 0: return font_get_face(env, a);
  case 1: return font_get_glyph(env, a, b, c);
  case 2: return font_get_glyph_h_advance(env, a, b);
  case 3: return face_copy_table(env, a, b, c);
  case 4: return buffer_copy_contents(env, a, b);
  case 5: return buffer_set_contents(env, a, b);
  case 6: return buffer_contents_realloc(env, a, b);
  case 7: buffer_contents_free(env, a); break;
  case 8: blob_free(env, a); break;
  case 9:
  case 10:
    if (wasm_runtime_validate_app_str_addr(inst, a)) {
      auto text = static_cast<char *>(wasm_runtime_addr_app_to_native(inst, a));
      if (id == 9) debugprint(env, text);
      else debugprint1(env, text, b);
    }
    break;
  }
  return 0;
}

extern "C" EMSCRIPTEN_KEEPALIVE
bool font_exception(wasm_exec_env_t env) {
  return wasm_runtime_get_exception(wasm_runtime_get_module_inst(env)) != nullptr;
}

static_assert(sizeof(hb::wasm::blob_t) == 8 &&
              sizeof(hb::wasm::buffer_contents_t) == 12 &&
              sizeof(hb::wasm::glyph_info_t) == 20 &&
              sizeof(hb::wasm::glyph_position_t) == 20);

// Mirror only the ABI records an import reads or writes. Both memories
// have the same fixed extent. Check each range before adding the host base.
EM_JS(int, execute_table, (wasm_exec_env_t ctx, uint8_t *base, unsigned size,
                           int limit, int font, int buffer), {
  let mem, view, instance;
  const call = (id, a, b, c) => {
    const result = _font_import(ctx, id, a, b, c);
    if (_font_exception(ctx)) throw Error('host work');
    return result;
  };
  function copy(p, n, toHost) {
    if (!Number.isInteger(p) || p < 0 || p + n > size) throw RangeError();
    if (toHost) HEAPU8.set(mem.subarray(p, p + n), base + p);
    else mem.set(HEAPU8.subarray(base + p, base + p + n), p);
  }
  function words(p) { return view.getUint32(p, true); }
  function glyphs(p, toHost) {
    const n = words(p) * 20;
    copy(words(p + 4), n, toHost);
    copy(words(p + 8), n, toHost);
  }
  function contents(id, p, a, b) {
    copy(p, 12, true);
    if (id === 5 || id === 6) glyphs(p, true);
    const ok = call(id, a, b);
    copy(p, 12, false);
    if (ok && (id === 4 || id === 6)) glyphs(p, false);
    return ok;
  }
  function print(p, n) {
    const end = mem.indexOf(0, p);
    if (end < p) throw RangeError();
    copy(p, end + 1 - p, true);
    call(n === undefined ? 9 : 10, p, n);
  }
  const env = {
    __proto__: null,
    font_get_face: f => call(0, f),
    font_get_glyph: (f, cp, vs) => call(1, f, cp, vs),
    font_get_glyph_h_advance: (f, gid) => call(2, f, gid),
    face_copy_table(f, tag, p) {
      copy(p, 8, true);
      const ok = call(3, f, tag, p);
      copy(p, 8, false);
      if (ok) copy(words(p + 4), words(p), false);
      return ok;
    },
    buffer_copy_contents: (b, p) => contents(4, p, b, p),
    buffer_set_contents: (b, p) => contents(5, p, b, p),
    buffer_contents_realloc: (p, n) => contents(6, p, p, n),
    buffer_contents_free: p => contents(7, p, p),
    blob_free(p) {
      copy(p, 8, true);
      call(8, p);
      copy(p, 8, false);
    },
    debugprint: print, debugprint1: print
  };
  try {
    instance = new WebAssembly.Instance(Module.fontCode, { env });
    const exports = instance.exports;
    if (!exports.memory || !exports.fuel || typeof exports.shape !== 'function') return -1;
    mem = new Uint8Array(exports.memory.buffer);
    if (mem.length !== size) return -1;
    view = new DataView(mem.buffer);
    exports.fuel.value = limit;
    return exports.shape(0, font, buffer, 0, 0) ? 1 : 0;
  } catch {
    if (!instance) return -1;
    return instance.exports.fuel.value < 0 ? -2 : -3;
  }
});

extern "C" bool __real_wasm_runtime_call_wasm_a(
    wasm_exec_env_t, wasm_function_inst_t, uint32_t, wasm_val_t *, uint32_t, wasm_val_t *);

extern "C" bool __wrap_wasm_runtime_call_wasm_a(
    wasm_exec_env_t env, wasm_function_inst_t fn, uint32_t nr, wasm_val_t *results,
    uint32_t na, wasm_val_t *args) {
  auto inst = wasm_runtime_get_module_inst(env);
  auto plan = static_cast<hb_wasm_shape_plan_t *>(wasm_runtime_get_custom_data(inst));
  uint64_t start, size;
  int limit = font_instruction_limit(env);
  if (limit > 0 && nr == 1 && na == 5 && plan && !plan->used &&
      !args[0].of.i32 && !args[3].of.i32 && !args[4].of.i32 &&
      fn == wasm_runtime_lookup_function(inst, "shape") &&
      wasm_runtime_get_app_addr_range(inst, 0, &start, &size) &&
      !start && !(size % 65536) && size <= UINT32_MAX &&
      prepare_table(wasm_runtime_get_module(inst), size / 65536)) {
    auto base = static_cast<uint8_t *>(wasm_runtime_addr_app_to_native(inst, 0));
    if (!base) return false;
    int status = execute_table(env, base, size, limit, args[1].of.i32, args[2].of.i32);
    if (status >= 0) {
      results[0].of.i32 = status;
      return true;
    }
    if (status != -1) {
      if (!wasm_runtime_get_exception(inst))
        wasm_runtime_set_exception(inst, status == -2 ? "instruction limit exceeded" : "font trap");
      return false;
    }
  }
  // Unsupported modules or engines take the original metered interpreter.
  return __real_wasm_runtime_call_wasm_a(env, fn, nr, results, na, args);
}
