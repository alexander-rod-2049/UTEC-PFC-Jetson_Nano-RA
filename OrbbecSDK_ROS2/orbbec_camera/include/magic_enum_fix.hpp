#pragma once
#include <string>
#include <string_view>

namespace magic_enum {
    template<typename T>
    constexpr std::string_view enum_name(T value) {
        return "enum_value";
    }
}
