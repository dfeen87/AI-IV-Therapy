// Synthetic research only. Separate process; no controller or device linkage.
#include "../identifiability/verification_engine.hpp"
#include <iostream>
#include <optional>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
using namespace ai_iv::identifiability;
constexpr std::size_t max_wire = 1024;
constexpr std::int64_t max_component = 1000000000;

bool digest(const std::string& s) {
    if (s.size() != 64) return false;
    for (char c : s)
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    return true;
}

std::int64_t component(const std::string& s) {
    if (s.empty() || s.size() > 10 || (s.size() > 1 && s[0] == '0'))
        throw std::domain_error("invalid component");
    std::int64_t n = 0;
    for (char c : s) {
        if (c < '0' || c > '9') throw std::domain_error("invalid digit");
        n = n * 10 + (c - '0'); // at most 10 decimal digits
    }
    if (n > max_component) throw std::domain_error("component domain");
    return n;
}

Rational rational(const std::string& s) {
    const auto slash = s.find('/');
    const Rational value(component(s.substr(0, slash)),
                         slash == std::string::npos ? 1 : component(s.substr(slash + 1)));
    if (value.str() != s) throw std::domain_error("noncanonical rational");
    return value;
}

std::vector<std::string> read_frame() {
    std::string bytes;
    char c;
    while (std::cin.get(c)) {
        if (bytes.size() == max_wire) throw std::domain_error("oversized frame");
        if (c != '\n' && (c < 32 || c > 126)) throw std::domain_error("non-ASCII frame");
        bytes.push_back(c);
    }
    if (!std::cin.eof() || bytes.empty() || bytes.back() != '\n')
        throw std::domain_error("incomplete frame");
    std::vector<std::string> fields;
    std::size_t pos = 0;
    while (pos < bytes.size()) {
        const auto end = bytes.find('\n', pos);
        fields.push_back(bytes.substr(pos, end-pos));
        pos = end + 1;
    }
    if (fields.size() != 12 || fields[0] != "SHADOW_EXACT_LINEAR_V1" ||
        !digest(fields[1]) || !digest(fields[2]))
        throw std::domain_error("incorrect protocol or identity");
    return fields;
}

void interval(const std::optional<Interval>& value) {
    if (value) std::cout << value->lo.str() << '\n' << value->hi.str() << '\n';
    else std::cout << "-\n-\n";
}
} // namespace

int main() {
    using namespace ai_iv::identifiability;
    try {
        const auto f = read_frame();
        std::optional<Interval> prior;
        if (f[9] == "BOUNDED") prior = Interval{rational(f[10]), rational(f[11])};
        else if (f[9] != "NONE" || f[10] != "-" || f[11] != "-")
            throw std::domain_error("invalid prior framing");
        const LinearQuery q{{rational(f[3]), rational(f[4]), rational(f[5])},
                            prior, rational(f[6]), {rational(f[7]), rational(f[8])}};
        const auto result = audit_exact_linear(q);
        if (result.scope != Scope::ExactLinearFamily || !result.compatible_members.empty() ||
            result.witness_ids.size() > 2)
            throw std::domain_error("unsupported result shape");
        for (const auto& id : result.witness_ids)
            if (id != "linear_family_lower_endpoint" && id != "linear_family_upper_endpoint")
                throw std::domain_error("unsupported witness");
        std::cout << "SHADOW_LINEAR_RESULT_V1\n" << f[1] << '\n' << f[2] << '\n'
                  << name(result.gate) << '\n' << name(result.reason) << '\n'
                  << name(result.scope) << '\n';
        interval(result.hidden_enclosure);
        interval(result.k21_interval);
        std::cout << (result.structural_gain_ratio ? result.structural_gain_ratio->str() : "-") << '\n'
                  << (result.proven_no_common_constant_drive ? "1" : "0") << '\n'
                  << (result.conditional_on_external_kernel ? "1" : "0") << '\n'
                  << result.witness_ids.size() << '\n';
        for (const auto& id : result.witness_ids) std::cout << id << '\n';
        std::cout.flush();
        return std::cout ? 0 : 3;
    } catch (const std::exception&) {
        // No partial audit, user input, or exception text emitted on failure.
        std::cerr << "invalid shadow replay request\n";
        return 2;
    }
}
