#include "s2t/json.hpp"

#include <cctype>
#include <charconv>
#include <cstdlib>
#include <sstream>

namespace s2t {

namespace {

void append_utf8(std::string& out, uint32_t cp) {
    if (cp <= 0x7F) {
        out.push_back(static_cast<char>(cp));
    } else if (cp <= 0x7FF) {
        out.push_back(static_cast<char>(0xC0 | ((cp >> 6) & 0x1F)));
        out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
    } else if (cp <= 0xFFFF) {
        out.push_back(static_cast<char>(0xE0 | ((cp >> 12) & 0x0F)));
        out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
        out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
    } else if (cp <= 0x10FFFF) {
        out.push_back(static_cast<char>(0xF0 | ((cp >> 18) & 0x07)));
        out.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
        out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
        out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
    } else {
        // Replacement character U+FFFD
        out.append("\xEF\xBF\xBD");
    }
}

class Parser {
public:
    explicit Parser(std::string_view input) : input_(input) {}

    JsonValue parse() {
        skip_ws();
        JsonValue val = parse_value(0);
        skip_ws();
        if (pos_ != input_.size()) {
            throw JsonError("Unexpected trailing characters in JSON input.");
        }
        return val;
    }

private:
    static constexpr int kMaxDepth = 128;
    std::string_view input_;
    size_t pos_ = 0;

    void skip_ws() {
        while (pos_ < input_.size()) {
            char c = input_[pos_];
            if (c == ' ' || c == '\t' || c == '\r' || c == '\n') {
                ++pos_;
            } else {
                break;
            }
        }
    }

    char peek() const {
        if (pos_ >= input_.size()) {
            throw JsonError("Unexpected end of JSON input.");
        }
        return input_[pos_];
    }

    char get() {
        char c = peek();
        ++pos_;
        return c;
    }

    uint32_t parse_hex4() {
        if (pos_ + 4 > input_.size()) {
            throw JsonError("Incomplete \\uXXXX escape in JSON string.");
        }
        uint32_t value = 0;
        for (int i = 0; i < 4; ++i) {
            char c = input_[pos_++];
            value <<= 4;
            if (c >= '0' && c <= '9') {
                value |= static_cast<uint32_t>(c - '0');
            } else if (c >= 'a' && c <= 'f') {
                value |= static_cast<uint32_t>(10 + (c - 'a'));
            } else if (c >= 'A' && c <= 'F') {
                value |= static_cast<uint32_t>(10 + (c - 'A'));
            } else {
                throw JsonError("Invalid hex digit in \\uXXXX escape.");
            }
        }
        return value;
    }

    std::string parse_string() {
        if (get() != '"') {
            throw JsonError("Expected '\"' at start of JSON string.");
        }
        std::string out;
        while (pos_ < input_.size()) {
            char c = get();
            if (c == '"') {
                return out;
            }
            if (c == '\\') {
                char esc = get();
                switch (esc) {
                    case '"': out.push_back('"'); break;
                    case '\\': out.push_back('\\'); break;
                    case '/': out.push_back('/'); break;
                    case 'b': out.push_back('\b'); break;
                    case 'f': out.push_back('\f'); break;
                    case 'n': out.push_back('\n'); break;
                    case 'r': out.push_back('\r'); break;
                    case 't': out.push_back('\t'); break;
                    case 'u': {
                        uint32_t cp = parse_hex4();
                        if (cp >= 0xD800 && cp <= 0xDBFF) {
                            if (pos_ + 2 <= input_.size() && input_[pos_] == '\\' && input_[pos_ + 1] == 'u') {
                                pos_ += 2;
                                uint32_t low = parse_hex4();
                                if (low >= 0xDC00 && low <= 0xDFFF) {
                                    cp = 0x10000 + (((cp - 0xD800) << 10) | (low - 0xDC00));
                                }
                            }
                        }
                        append_utf8(out, cp);
                        break;
                    }
                    default:
                        throw JsonError("Invalid escape sequence in JSON string.");
                }
            } else {
                out.push_back(c);
            }
        }
        throw JsonError("Unterminated JSON string.");
    }

    double parse_number() {
        size_t start = pos_;
        if (pos_ < input_.size() && input_[pos_] == '-') ++pos_;
        if (pos_ >= input_.size() || !std::isdigit(static_cast<unsigned char>(input_[pos_]))) {
            throw JsonError("Invalid JSON number.");
        }
        if (input_[pos_] == '0') {
            ++pos_;
        } else {
            while (pos_ < input_.size() && std::isdigit(static_cast<unsigned char>(input_[pos_]))) {
                ++pos_;
            }
        }
        if (pos_ < input_.size() && input_[pos_] == '.') {
            ++pos_;
            if (pos_ >= input_.size() || !std::isdigit(static_cast<unsigned char>(input_[pos_]))) {
                throw JsonError("Invalid fractional JSON number.");
            }
            while (pos_ < input_.size() && std::isdigit(static_cast<unsigned char>(input_[pos_]))) {
                ++pos_;
            }
        }
        if (pos_ < input_.size() && (input_[pos_] == 'e' || input_[pos_] == 'E')) {
            ++pos_;
            if (pos_ < input_.size() && (input_[pos_] == '+' || input_[pos_] == '-')) ++pos_;
            if (pos_ >= input_.size() || !std::isdigit(static_cast<unsigned char>(input_[pos_]))) {
                throw JsonError("Invalid exponent in JSON number.");
            }
            while (pos_ < input_.size() && std::isdigit(static_cast<unsigned char>(input_[pos_]))) {
                ++pos_;
            }
        }
        std::string slice(input_.substr(start, pos_ - start));
        char* end_ptr = nullptr;
        double val = std::strtod(slice.c_str(), &end_ptr);
        if (!end_ptr || *end_ptr != '\0') {
            throw JsonError("Failed to parse JSON number.");
        }
        return val;
    }

    JsonValue parse_array(int depth) {
        get();  // '['
        skip_ws();
        JsonValue::Array arr;
        if (peek() == ']') {
            get();
            return JsonValue(std::move(arr));
        }
        while (true) {
            skip_ws();
            arr.push_back(parse_value(depth + 1));
            skip_ws();
            char c = get();
            if (c == ']') break;
            if (c != ',') throw JsonError("Expected ',' or ']' in JSON array.");
        }
        return JsonValue(std::move(arr));
    }

    JsonValue parse_object(int depth) {
        get();  // '{'
        skip_ws();
        JsonValue::Object obj;
        if (peek() == '}') {
            get();
            return JsonValue(std::move(obj));
        }
        while (true) {
            skip_ws();
            std::string key = parse_string();
            skip_ws();
            if (get() != ':') throw JsonError("Expected ':' after JSON object key.");
            skip_ws();
            JsonValue val = parse_value(depth + 1);
            obj.insert_or_assign(std::move(key), std::move(val));
            skip_ws();
            char c = get();
            if (c == '}') break;
            if (c != ',') throw JsonError("Expected ',' or '}' in JSON object.");
        }
        return JsonValue(std::move(obj));
    }

    JsonValue parse_literal(std::string_view lit, JsonValue val) {
        if (input_.substr(pos_, lit.size()) != lit) {
            throw JsonError("Invalid JSON literal.");
        }
        pos_ += lit.size();
        return val;
    }

    JsonValue parse_value(int depth) {
        if (depth > kMaxDepth) {
            throw JsonError("JSON nesting depth exceeded limit.");
        }
        skip_ws();
        char c = peek();
        switch (c) {
            case '{': return parse_object(depth);
            case '[': return parse_array(depth);
            case '"': return JsonValue(parse_string());
            case 't': return parse_literal("true", JsonValue(true));
            case 'f': return parse_literal("false", JsonValue(false));
            case 'n': return parse_literal("null", JsonValue(nullptr));
            default:
                if (c == '-' || std::isdigit(static_cast<unsigned char>(c))) {
                    return JsonValue(parse_number());
                }
                throw JsonError("Unexpected character while parsing JSON.");
        }
    }
};

}  // namespace

JsonValue parse_json(std::string_view input) {
    Parser p(input);
    return p.parse();
}

std::string json_escape(std::string_view s) {
    std::string out;
    out.reserve(s.size() + 8);
    for (unsigned char c : s) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    char buf[7];
                    std::snprintf(buf, sizeof(buf), "\\u%04x", static_cast<unsigned>(c));
                    out += buf;
                } else {
                    out.push_back(static_cast<char>(c));
                }
        }
    }
    return out;
}

}  // namespace s2t
