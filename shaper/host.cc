// Deliberately unaware of Lua. Feed stdin as a single HarfBuzz buffer and
// require one named shaper, so a failed load cannot silently fall back.
#include <chrono>
#include <hb.h>
#include <iostream>
#include <iterator>
#include <string>

// Optional read-only table for filesystem tests. Other tables, including
// the executable Wasm, always come from the original font.
struct Tables {
  hb_face_t *font;
  hb_blob_t *files;
};

static hb_blob_t *lookup(hb_face_t *, hb_tag_t tag, void *data) {
  auto *t = static_cast<Tables *>(data);
  return tag == HB_TAG('F', 'S', 'y', 's')
             ? hb_blob_reference(t->files)
             : hb_face_reference_table(t->font, tag);
}

int main(int argc, char **argv) {
  if (argc != 3 && argc != 4)
    return 64;
  auto *blob = hb_blob_create_from_file_or_fail(argv[1]);
  if (!blob)
    return 66;
  const char *shapers[] = {argv[2], nullptr};
  std::string input(std::istreambuf_iterator<char>(std::cin), {});
  Tables t{hb_face_create(blob, 0), nullptr};
  if (argc == 4 && !(t.files = hb_blob_create_from_file_or_fail(argv[3])))
    return 66;
  auto *face = t.files ? hb_face_create_for_tables(lookup, &t, nullptr)
                       : hb_face_reference(t.font);
  auto *font = hb_font_create(face);
  auto *buffer = hb_buffer_create();
  hb_buffer_add_utf8(buffer, input.data(), input.size(), 0, input.size());
  hb_buffer_guess_segment_properties(buffer);
  auto start = std::chrono::steady_clock::now();
  bool ok = hb_shape_full(font, buffer, nullptr, 0, shapers);
  auto elapsed = std::chrono::steady_clock::now() - start;
  unsigned n = 0;
  auto *info = hb_buffer_get_glyph_infos(buffer, &n);
  auto *pos = hb_buffer_get_glyph_positions(buffer, nullptr);
  std::cerr
      << "HarfBuzz " << hb_version_string() << " shaper=" << argv[2]
      << " result=" << ok << " input=" << input.size() << " count=" << n
      << " us="
      << std::chrono::duration_cast<std::chrono::microseconds>(elapsed).count()
      << "\n";
  if (ok)
    for (unsigned i = 0; i < n; ++i) {
      char name[128];
      hb_font_glyph_to_string(font, info[i].codepoint, name, sizeof(name));
      std::cout << name << ' ' << info[i].codepoint << ' ' << info[i].cluster
                << ' ' << pos[i].x_advance << ' ' << pos[i].x_offset << ' '
                << pos[i].y_offset << '\n';
    }
  hb_buffer_destroy(buffer);
  hb_font_destroy(font);
  hb_face_destroy(face);
  hb_face_destroy(t.font);
  hb_blob_destroy(t.files);
  hb_blob_destroy(blob);
  return ok ? 0 : 2;
}
