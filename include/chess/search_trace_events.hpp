#pragma once
#include <bit>
#include <cstdint>
#include <stdexcept>

namespace skaks_lab {
static_assert(std::endian::native == std::endian::little);
inline constexpr char magic[] = "SKAKS_NNUE_V1";
enum Op : uint32_t { Push, Null, Pop, Eval, Hit };
constexpr uint32_t shift = 29, mask = (1u << shift) - 1, bias = 1u << 28;
constexpr uint32_t max_events = 1u << 26, max_ply = 246;
} // namespace skaks_lab
