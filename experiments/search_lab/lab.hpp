#pragma once
#include <fstream>
#include <unordered_map>
#include <string>

namespace chess::lab {
// Single-thread experiments only. Each run selects exactly one intervention.
inline const std::string mode = std::getenv("LAB") ? std::getenv("LAB") : "base";
inline const bool collect = mode == "collect", audit = mode == "audit";
inline const bool cached = mode == "cached", missing = mode == "missing";
inline const bool quiet = mode == "quiet", internal = mode == "internal" || cached || missing;
inline const bool oracle = mode == "oracle" || quiet || internal;
inline const bool policy = mode == "policy";
inline const bool risk = mode == "risk", unstable = mode == "unstable";
inline std::ofstream samples;
inline std::unordered_map<uint64_t, std::pair<int, int>> hints;
inline uint64_t probes = 0;
using Features = std::array<float, 12>;

struct Model {
  float weights[8][12]{}, bias[8]{}, output[8]{}, intercept{}, threshold{};
  float operator()(const Features& x) const {
    float z = intercept;
    for (int i = 0; i < 8; ++i) {
      float a = bias[i];
      for (unsigned j = 0; j < 12; ++j) a += weights[i][j] * x[j];
      z += std::max(a, 0.f) * output[i];
    }
    return z;
  }
};
inline Model model;
inline bool initialize() {
  if (collect || audit) {
    samples.open(mode + ".txt");
    if (!samples) std::abort();
  }
  if (oracle) {
    std::ifstream in("hints.txt");
    uint64_t key;
    int depth, move;
    while (in >> key >> depth >> move) {
      if (hints[key].first <= depth) hints[key] = {depth, move};
    }
    if (hints.empty()) std::abort();
  }
  if (policy || risk) {
    std::ifstream in(mode + ".weights");
    for (auto& row : model.weights) for (auto& w : row) in >> w;
    for (auto& w : model.bias) in >> w;
    for (auto& w : model.output) in >> w;
    if (!(in >> model.intercept >> model.threshold)) std::abort();
  }
  return true;
}
inline const bool ready = initialize();

inline int id(const Move& m) {
  return (m.from * 64 + m.to) * 16 + int(m.promo_pc);
}

inline Features features(const Move& m, int rank, int history, int depth,
                         bool pv, bool cut, bool improving) {
  const int piece = (int(m.moving_pc) - 1) % 6;
  return {float(rank) / 8, std::clamp(history / 4096.f, -3.f, 3.f),
          depth / 8.f, float(pv), float(cut), float(improving),
          float(piece == 0), float(piece == 1), float(piece == 2),
          float(piece == 3), float(piece == 4),
          (std::abs(int(m.to % 8) * 2 - 7) + std::abs(int(m.to / 8) * 2 - 7)) / 14.f};
}

inline void sample(char kind, int label, const Features& x) {
  samples << kind << ' ' << label;
  for (float v : x) samples << ' ' << v;
  samples << '\n';
}
}
