// Word count, map, in C++. Same definition of a word as apps/python/wc_map.py: a run of ASCII letters
// and digits, lower-cased; every other byte is a separator.
#include <cstdio>
#include <string>

int main() {
    std::string word;
    static char in[1 << 16], out[1 << 16];
    setvbuf(stdout, out, _IOFBF, sizeof out);
    size_t n;
    auto flush = [&] {
        if (!word.empty()) {
            fwrite(word.data(), 1, word.size(), stdout);
            fputs("\t1\n", stdout);
            word.clear();
        }
    };
    while ((n = fread(in, 1, sizeof in, stdin)) > 0) {
        for (size_t i = 0; i < n; i++) {
            unsigned char c = in[i];
            if (c >= 'A' && c <= 'Z') word.push_back(char(c + 32));
            else if ((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9')) word.push_back(char(c));
            else flush();
        }
    }
    flush();
    return 0;
}
