// Serialize positions, nominal characters and metrics. The browser renders
// the same TTF as text, including its COLR layers.
#include <cstdio>
#include <emscripten.h>
#include <hb.h>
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
  for (unsigned i = 0; i < n; ++i) {
    auto gid = info[i].codepoint;
    auto &p = pos[i];
    add("%s[%u,%u,%d,%d,%d]", i ? "," : "", gid, info[i].cluster, p.x_advance,
        p.x_offset, p.y_offset);
  }
  // Reverse the nominal cmap of this face, including the three older
  // counter rows. Never synthesize a replacement for an unmapped glyph.
  unsigned count = hb_face_get_glyph_count(face);
  std::vector<hb_codepoint_t> characters(count);
  auto *set = hb_set_create();
  hb_face_collect_unicodes(face, set);
  hb_codepoint_t cp = HB_SET_VALUE_INVALID, gid;
  while (hb_set_next(set, &cp))
    if (hb_font_get_nominal_glyph(font, cp, &gid) && gid < count)
      characters[gid] = cp;
  hb_set_destroy(set);

  add("],\"upem\":%u,\"metrics\":{", hb_face_get_upem(face));
  std::vector<bool> emitted(count);
  bool comma = false;
  for (unsigned i = 0; i < n; ++i) {
    gid = info[i].codepoint;
    if (gid >= count || emitted[gid])
      continue;
    emitted[gid] = true;
    hb_glyph_extents_t box{};
    hb_font_get_glyph_extents(font, gid, &box);
    add("%s\"%u\":[%u,%d,%d,%d,%d]", comma ? "," : "", gid, characters[gid],
        box.x_bearing, box.y_bearing, box.width, box.height);
    comma = true;
  }
  result += "}}";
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
