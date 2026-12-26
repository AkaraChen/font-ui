// Feed a single UTF-8 buffer to HarfBuzz and serialize the actual glyphs
// and COLR v0 outlines. No FSys, CLI or extra imports in the browser.
#include <cstdio>
#include <emscripten.h>
#include <hb-ot.h>
#include <string>
#include <vector>

static hb_blob_t *without_wasm(hb_face_t *, hb_tag_t tag, void *data) {
  return tag == HB_TAG('W', 'a', 's', 'm')
             ? hb_blob_get_empty()
             : hb_face_reference_table(static_cast<hb_face_t *>(data), tag);
}

static std::string result;
template <typename... Args> static void add(const char *format, Args... args) {
  char part[160];
  snprintf(part, sizeof(part), format, args...);
  result += part;
}

// Path coordinates stay in font units. The SVG view flips the y axis once.
static hb_draw_funcs_t *drawing() {
  auto *d = hb_draw_funcs_create();
  hb_draw_funcs_set_move_to_func(
      d,
      [](hb_draw_funcs_t *, void *, hb_draw_state_t *, float x, float y,
         void *) { add("M%g %g", x, y); },
      nullptr, nullptr);
  hb_draw_funcs_set_line_to_func(
      d,
      [](hb_draw_funcs_t *, void *, hb_draw_state_t *, float x, float y,
         void *) { add("L%g %g", x, y); },
      nullptr, nullptr);
  hb_draw_funcs_set_quadratic_to_func(
      d,
      [](hb_draw_funcs_t *, void *, hb_draw_state_t *, float a, float b,
         float x, float y, void *) { add("Q%g %g %g %g", a, b, x, y); },
      nullptr, nullptr);
  hb_draw_funcs_set_cubic_to_func(
      d,
      [](hb_draw_funcs_t *, void *, hb_draw_state_t *, float a, float b,
         float c, float e, float x, float y,
         void *) { add("C%g %g %g %g %g %g", a, b, c, e, x, y); },
      nullptr, nullptr);
  hb_draw_funcs_set_close_path_func(
      d,
      [](hb_draw_funcs_t *, void *, hb_draw_state_t *, void *) {
        result += 'Z';
      },
      nullptr, nullptr);
  return d;
}

static void serialize(hb_font_t *font, hb_buffer_t *buffer) {
  auto *face = hb_font_get_face(font);
  unsigned n;
  auto *info = hb_buffer_get_glyph_infos(buffer, &n);
  auto *pos = hb_buffer_get_glyph_positions(buffer, nullptr);
  hb_codepoint_t first;
  bool controls = n && hb_font_get_nominal_glyph(font, 0xe100, &first) &&
                  first == info[0].codepoint;
  bool frame = n && hb_font_get_nominal_glyph(font, 0xe300, &first) &&
               first == info[0].codepoint;
  add("{\"controls\":%s,\"frame\":%s,\"glyphs\":[", controls ? "true" : "false",
      frame ? "true" : "false");
  auto *draw = drawing();
  for (unsigned i = 0; i < n; ++i) {
    auto gid = info[i].codepoint;
    auto &p = pos[i];
    add("%s[%u,%u,%d,%d,%d]", i ? "," : "", gid, info[i].cluster, p.x_advance,
        p.x_offset, p.y_offset);
  }
  result += "],\"ink\":{";
  std::vector<bool> emitted(hb_face_get_glyph_count(face));
  for (unsigned i = 0; i < n; ++i) {
    auto gid = info[i].codepoint;
    if (gid >= emitted.size() || emitted[gid])
      continue;
    emitted[gid] = true;
    add("%s\"%u\":[", i ? "," : "", gid);
    unsigned count =
        hb_ot_color_glyph_get_layers(face, gid, 0, nullptr, nullptr);
    std::vector<hb_ot_color_layer_t> layers(count);
    if (count)
      hb_ot_color_glyph_get_layers(face, gid, 0, &count, layers.data());
    else
      layers.push_back({gid, 0xffff});
    bool comma = false;
    for (auto layer : layers) {
      hb_color_t color = HB_COLOR(0, 0, 0, 255);
      unsigned one = 1;
      if (layer.color_index != 0xffff)
        hb_ot_color_palette_get_colors(face, 0, layer.color_index, &one,
                                       &color);
      add("%s[\"#%02x%02x%02x%02x\",\"", comma ? "," : "",
          hb_color_get_red(color), hb_color_get_green(color),
          hb_color_get_blue(color), hb_color_get_alpha(color));
      hb_font_draw_glyph(font, layer.glyph, draw, nullptr);
      result += "\"]";
      comma = true;
    }
    result += ']';
  }
  result += "}}";
  hb_draw_funcs_destroy(draw);
}

extern "C" EMSCRIPTEN_KEEPALIVE const char *shape(const char *bytes,
                                                  unsigned size,
                                                  const char *text, int length,
                                                  int disable) {
  auto *blob =
      hb_blob_create(bytes, size, HB_MEMORY_MODE_READONLY, nullptr, nullptr);
  auto *original = hb_face_create(blob, 0);
  auto *face = disable
                   ? hb_face_create_for_tables(without_wasm, original, nullptr)
                   : hb_face_reference(original);
  auto *font = hb_font_create(face);
  auto *buffer = hb_buffer_create();
  hb_buffer_add_utf8(buffer, text, length, 0, length);
  hb_buffer_guess_segment_properties(buffer);
  const char *shapers[] = {"wasm", nullptr};
  result.clear();
  if (hb_shape_full(font, buffer, nullptr, 0, shapers))
    serialize(font, buffer);
  hb_buffer_destroy(buffer);
  hb_font_destroy(font);
  hb_face_destroy(face);
  hb_face_destroy(original);
  hb_blob_destroy(blob);
  return result.empty() ? nullptr : result.c_str();
}
