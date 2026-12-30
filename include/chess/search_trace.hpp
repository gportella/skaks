#pragma once

// The lab is single-threaded. Playing builds discard every hook.
#ifndef SKAKS_TRACE
#define SKAKS_NOTE(...) ((void)0)
#define SKAKS_PHASE(...) ((void)0)
#else
#define SKAKS_NOTE(...) do { __VA_ARGS__; } while (false)
#define SKAKS_PHASE(name, phase) skaks_lab::Scope name(skaks_lab::phase)

#include "search_trace_events.hpp"
#include <array>
#include <chrono>
#include <vector>

namespace skaks_lab {
enum Phase { main_tree, aspiration, iid, singular, null_move, probcut, razor,
             reduced, verification, scout, retry, count };
inline constexpr std::array<const char*, count> names{
    "main", "aspiration_retry", "iid", "singular", "null", "probcut",
    "razor", "lmr", "lmr_verify", "pvs", "pvs_retry"};
struct Cost {
  uint64_t calls{}, nodes{}, qnodes{}, handoffs{}, pushes{}, nulls{}, unused{},
      requests{}, hits{}, big{}, small{};
  std::chrono::steady_clock::duration elapsed{};
};
inline std::array<Cost, count> costs;
inline Phase current = main_tree;
inline Phase root_phase(bool again) { return again ? aspiration : main_tree; }
inline Phase full_phase(int reduction) { return reduction > 0 ? verification : count; }
inline Cost& cost() { return costs[current]; }
inline std::chrono::steady_clock::time_point last;
inline void charge() {
  const auto now = std::chrono::steady_clock::now();
  cost().elapsed += now - last;
  last = now;
}
// Charge descendants to their innermost active search operation.
struct Scope {
  Phase parent = current;
  bool active;
  explicit Scope(Phase next) : active(next != count) {
    if (!active) return;
    charge();
    current = next;
    ++cost().calls;
  }
  ~Scope() {
    if (!active) return;
    charge();
    current = parent;
  }
};

inline std::vector<uint32_t> events;
struct Frame { Phase owner; uint64_t misses; bool is_null; };
inline std::vector<Frame> stack;
inline uint64_t misses;
inline void emit(Op op, uint32_t data = 0) {
  if (data > mask || events.size() >= max_events)
    throw std::runtime_error("trace limit exceeded");
  events.push_back((uint32_t(op) << shift) | data);
}
inline void push(Op op, uint32_t data) {
  if (stack.size() >= max_ply)
    throw std::runtime_error("trace exceeds incremental stack");
  stack.push_back({current, misses, op == Null});
  ++(op == Null ? cost().nulls : cost().pushes);
  emit(op, data);
}
inline void pop() {
  const auto frame = stack.at(stack.size() - 1);
  if (!frame.is_null && frame.misses == misses)
    ++costs[frame.owner].unused;
  stack.pop_back();
  emit(Pop);
}
inline void score(int value, bool hit) {
  ++cost().requests;
  if (hit) ++cost().hits;
  else ++misses;
  emit(hit ? Hit : Eval, uint32_t(value) + bias);
}
} // namespace skaks_lab
#endif
