// Word count, reduce and combine, in C++: add up the counts of each run of equal keys.
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <string>

int main() {
    std::ios::sync_with_stdio(false);
    std::string line, current;
    long long total = 0;
    bool any = false;
    while (std::getline(std::cin, line)) {
        size_t tab = line.find('\t');
        std::string key = line.substr(0, tab);
        long long value = tab == std::string::npos ? 0 : atoll(line.c_str() + tab + 1);
        if (!any || key != current) {
            if (any) std::cout << current << '\t' << total << '\n';
            current = key, total = 0, any = true;
        }
        total += value;
    }
    if (any) std::cout << current << '\t' << total << '\n';
    return 0;
}
