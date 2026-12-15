"""llama.cpp-omni için Windows yamaları (idempotent).

- src/llama-mmap.h: std::string kullanıyor ama <string> eklenmemiş.
- src/llama-moe-slot.cpp: Windows dalı var ama POSIX 'struct iovec' ve 'ssize_t' Windows'ta tanımsız.
- tools/omni/voxcpm2/voxcpm2_cli.cpp: metin argv'den okunuyor; Windows'ta argv ANSI kod sayfasında (cp1254)
  geldiği için Türkçe harfler bozuluyor ve model anlamsız konuşuyor. --text-file / --prompt-text-file
  seçenekleri metni UTF-8 dosyadan okur.
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]) / "src"
mm = src / "llama-mmap.h"
t = mm.read_text(encoding="utf-8")
if "#include <string>" not in t:
    t = t.replace("#include <cstdio>", "#include <cstdio>\n#include <string>", 1)
    mm.write_text(t, encoding="utf-8", newline="\n")
    print("yama: llama-mmap.h <string>")

ms = src / "llama-moe-slot.cpp"
t = ms.read_text(encoding="utf-8")
marker = "// gip-windows-yamasi"
if marker not in t:
    old = "#ifdef _WIN32\n#include <fcntl.h>\n#include <io.h>\n"
    new = (old + f"{marker}\n#include <BaseTsd.h>\ntypedef SSIZE_T ssize_t;\n"
           "struct iovec { void * iov_base; size_t iov_len; };\n")
    if old not in t:
        sys.exit("llama-moe-slot.cpp beklenen yerde değil; yama uygulanamadı")
    ms.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\n")
    print("yama: llama-moe-slot.cpp iovec/ssize_t")

HELPER = r'''// gip-windows-yamasi: Windows argv UTF-8 degil; metni UTF-8 dosyadan oku
static std::string gip_read_utf8(const char * path) {
    std::ifstream f(path, std::ios::binary);
    std::string s((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    if (s.size() >= 3 && (unsigned char) s[0] == 0xEF && (unsigned char) s[1] == 0xBB && (unsigned char) s[2] == 0xBF) s.erase(0, 3);
    while (!s.empty() && (s.back() == '\n' || s.back() == '\r')) s.pop_back();
    return s;
}

static bool parse_args('''
OLD_ARG = '        } else if (arg == "--prompt-text") {'
NEW_ARG = ('        } else if (arg == "--text-file") {\n'
           '            if (++i < argc) cfg.text = gip_read_utf8(argv[i]);\n'
           '        } else if (arg == "--prompt-text-file") {\n'
           '            if (++i < argc) cfg.prompt_text = gip_read_utf8(argv[i]);\n' + OLD_ARG)

cli = Path(sys.argv[1]) / "tools" / "omni" / "voxcpm2" / "voxcpm2_cli.cpp"
t = cli.read_bytes().decode("utf-8")
nl = "\r\n" if "\r\n" in t else "\n"
t = t.replace("\r\n", "\n")
if "--text-file" not in t:
    if "static bool parse_args(" not in t or OLD_ARG not in t:
        sys.exit("voxcpm2_cli.cpp beklenen yerde değil; yama uygulanamadı")
    t = t.replace("static bool parse_args(", HELPER, 1).replace(OLD_ARG, NEW_ARG, 1)
    if "#include <iterator>" not in t:
        t = t.replace("#include <fstream>", "#include <fstream>\n#include <iterator>", 1)
    cli.write_bytes(t.replace("\n", nl).encode("utf-8"))
    print("yama: voxcpm2_cli.cpp --text-file/--prompt-text-file")
