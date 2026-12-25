/* Capture byte-level system locale data only. No tests or Lua inputs. */
#include <ctype.h>
#include <locale.h>
#include <stdio.h>
#include <string.h>

int main(void) {
  if (!setlocale(LC_ALL, "pt_BR.iso88591"))
    return 1;
  putchar(localeconv()->decimal_point[0]);
  for (int c = 0; c < 256; c++) {
    putchar(toupper(c));
    putchar(tolower(c));
    putchar((!!isalpha(c)) | (!!islower(c) << 1) | (!!isupper(c) << 2) |
            (!!iscntrl(c) << 3) | (!!isgraph(c) << 4) | (!!ispunct(c) << 5) |
            (!!isspace(c) << 6) | (!!isalnum(c) << 7));
    char key[32] = {0}, byte[2] = {(char)c, 0};
    if (strxfrm(key, byte, sizeof key) >= sizeof key)
      return 2;
    if (fwrite(key, 1, sizeof key, stdout) != sizeof key)
      return 3;
  }
  return ferror(stdout);
}
