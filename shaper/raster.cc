// Render the actual GIDs and positions returned by the independent client.
// No text-to-glyph conversion or shaping takes place here.
#include <cairo-ft.h>
#include <ft2build.h>
#include FT_FREETYPE_H
#include <iostream>
#include <string>
#include <vector>

int main(int argc, char **argv) {
  FT_Library library;
  FT_Face face;
  if (argc != 3 || FT_Init_FreeType(&library) ||
      FT_New_Face(library, argv[1], 0, &face))
    return 1;
  double scale = 50. / face->units_per_EM;
  std::vector<cairo_glyph_t> run;
  int advance = 0, xa, xo, yo, cluster;
  unsigned gid;
  std::string name;
  while (std::cin >> name >> gid >> cluster >> xa >> xo >> yo) {
    run.push_back({gid, 32 + (advance + xo) * scale, 120 - yo * scale});
    advance += xa;
  }
  auto *surface = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, 634, 540);
  auto *cr = cairo_create(surface);
  auto *font = cairo_ft_font_face_create_for_ft_face(face, FT_LOAD_COLOR);
  cairo_set_font_face(cr, font);
  cairo_set_font_size(cr, 50);
  cairo_set_source_rgb(cr, 1, 1, 1);
  cairo_paint(cr);
  cairo_set_source_rgb(cr, 0, 0, 0);
  cairo_show_glyphs(cr, run.data(), run.size());
  bool ok =
      cairo_status(cr) == CAIRO_STATUS_SUCCESS &&
      cairo_surface_write_to_png(surface, argv[2]) == CAIRO_STATUS_SUCCESS;
  cairo_destroy(cr);
  cairo_surface_destroy(surface);
  cairo_font_face_destroy(font);
  FT_Done_Face(face);
  FT_Done_FreeType(library);
  return ok ? 0 : 1;
}
