// Shared code for the C++ solvers: instance reader, conflict graph, DSATUR,
// lower bound and JSON output. Mirrors greedy.py, instance.py and the bound
// functions of backtracking.py.
//
// Instance text format: whitespace-separated integers
//   n_exams n_students capacity
//   k e_1 ... e_k          (one record per student, 0-based exam ids)
//
// Result JSON (one object on stdout), same fields as the Python Result:
//   {"assignment": [...], "slots_used": k, "runtime_s": x, "nodes": n or null,
//    "status": "OPTIMAL" | "FEASIBLE" | "TIMEOUT", "seed": s or null}
#pragma once

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <iterator>
#include <optional>
#include <stdexcept>
#include <string>
#include <vector>

namespace examsched {

using Clock = std::chrono::steady_clock;
using u64 = std::uint64_t;

constexpr int CLIQUE_STARTS = 20;  // start vertices for the greedy clique bound

inline int popcount64(u64 x) {
#if defined(__GNUC__) || defined(__clang__)
    return __builtin_popcountll(x);
#else
    int c = 0;
    for (; x; x &= x - 1) ++c;
    return c;
#endif
}

inline int ctz64(u64 x) {
#if defined(__GNUC__) || defined(__clang__)
    return __builtin_ctzll(x);
#else
    int c = 0;
    while (!(x & 1)) { x >>= 1; ++c; }
    return c;
#endif
}

inline double seconds_since(Clock::time_point t0) {
    return std::chrono::duration<double>(Clock::now() - t0).count();
}

struct Instance {
    int n_exams = 0;
    long long capacity = 0;
    std::vector<std::vector<int>> students;
    std::vector<int> sizes;             // students per exam
    std::vector<std::vector<int>> adj;  // sorted conflict neighbors
};

// Reads the text format; throws std::runtime_error on malformed input.
inline Instance read_instance(const std::string& path) {
    std::ifstream in(path);
    if (!in) throw std::runtime_error("cannot open " + path);
    long long n_exams, n_students, capacity;
    if (!(in >> n_exams >> n_students >> capacity)) throw std::runtime_error("missing header");
    if (n_exams < 0 || n_students < 0 || capacity < 0) throw std::runtime_error("negative header value");
    Instance inst;
    inst.n_exams = static_cast<int>(n_exams);
    inst.capacity = capacity;
    inst.students.resize(static_cast<size_t>(n_students));
    for (auto& s : inst.students) {
        long long k;
        if (!(in >> k) || k < 0) throw std::runtime_error("bad student record");
        s.resize(static_cast<size_t>(k));
        for (auto& e : s) {
            long long v;
            if (!(in >> v)) throw std::runtime_error("unexpected end of instance data");
            if (v < 0 || v >= n_exams) throw std::runtime_error("exam id out of range");
            e = static_cast<int>(v);
        }
        std::vector<int> sorted = s;
        std::sort(sorted.begin(), sorted.end());
        if (std::adjacent_find(sorted.begin(), sorted.end()) != sorted.end())
            throw std::runtime_error("student enrolled twice in the same exam");
    }
    long long extra;
    if (in >> extra) throw std::runtime_error("trailing data after last student record");
    return inst;
}

// Computes exam sizes and the conflict graph (part of the timed solver work,
// like the cached properties of the Python Instance).
inline void build_graph(Instance& inst) {
    inst.sizes.assign(static_cast<size_t>(inst.n_exams), 0);
    inst.adj.assign(static_cast<size_t>(inst.n_exams), {});
    for (const auto& s : inst.students) {
        for (size_t i = 0; i < s.size(); ++i) {
            ++inst.sizes[s[i]];
            for (size_t j = i + 1; j < s.size(); ++j) {
                inst.adj[s[i]].push_back(s[j]);
                inst.adj[s[j]].push_back(s[i]);
            }
        }
    }
    for (auto& a : inst.adj) {
        std::sort(a.begin(), a.end());
        a.erase(std::unique(a.begin(), a.end()), a.end());
    }
}

// Throws if some exam is larger than a slot, so no schedule exists.
inline void check_feasible(const Instance& inst) {
    for (int e = 0; e < inst.n_exams; ++e)
        if (inst.sizes[e] > inst.capacity)
            throw std::runtime_error("exam " + std::to_string(e) + " is larger than the slot capacity");
}

// Relabels slots to 0..k-1 in increasing order of the original labels.
inline std::vector<int> compact_slots(const std::vector<int>& assignment) {
    std::vector<int> labels(assignment);
    std::sort(labels.begin(), labels.end());
    labels.erase(std::unique(labels.begin(), labels.end()), labels.end());
    std::vector<int> out(assignment.size());
    for (size_t i = 0; i < assignment.size(); ++i)
        out[i] = static_cast<int>(std::lower_bound(labels.begin(), labels.end(), assignment[i]) - labels.begin());
    return out;
}

inline int count_distinct(const std::vector<int>& assignment) {
    std::vector<int> labels(assignment);
    std::sort(labels.begin(), labels.end());
    return static_cast<int>(std::unique(labels.begin(), labels.end()) - labels.begin());
}

// DSATUR: next exam is the one with most distinct neighbor slots, ties by most
// uncolored neighbors, then lowest id; first-fit slot respecting capacity.
inline std::vector<int> dsatur(const Instance& inst) {
    const int n = inst.n_exams;
    const size_t words = static_cast<size_t>(n / 64 + 1);
    std::vector<int> slot(n, -1), sat(n, 0), uncolored_deg(n);
    std::vector<u64> seen(static_cast<size_t>(n) * words, 0);  // slots seen among neighbors
    std::vector<long long> load;
    for (int e = 0; e < n; ++e) uncolored_deg[e] = static_cast<int>(inst.adj[e].size());
    std::vector<char> blocked;
    for (int step = 0; step < n; ++step) {
        int pick = -1;
        for (int e = 0; e < n; ++e) {
            if (slot[e] >= 0) continue;
            if (pick < 0 || sat[e] > sat[pick] || (sat[e] == sat[pick] && uncolored_deg[e] > uncolored_deg[pick]))
                pick = e;
        }
        blocked.assign(load.size() + 1, 0);
        for (int f : inst.adj[pick])
            if (slot[f] >= 0) blocked[slot[f]] = 1;
        int t = static_cast<int>(load.size());
        for (size_t s = 0; s < load.size(); ++s)
            if (!blocked[s] && load[s] + inst.sizes[pick] <= inst.capacity) { t = static_cast<int>(s); break; }
        if (t == static_cast<int>(load.size())) load.push_back(0);
        slot[pick] = t;
        load[t] += inst.sizes[pick];
        for (int f : inst.adj[pick]) {
            if (slot[f] >= 0) continue;
            u64& word = seen[static_cast<size_t>(f) * words + static_cast<size_t>(t / 64)];
            const u64 bit = 1ULL << (t % 64);
            if (!(word & bit)) { word |= bit; ++sat[f]; }
            --uncolored_deg[f];
        }
    }
    return compact_slots(slot);
}

// A large clique found greedily from the highest-degree vertices.
inline std::vector<int> greedy_clique(const Instance& inst) {
    const int n = inst.n_exams;
    std::vector<int> order(n);
    for (int e = 0; e < n; ++e) order[e] = e;
    std::sort(order.begin(), order.end(), [&](int a, int b) {
        if (inst.adj[a].size() != inst.adj[b].size()) return inst.adj[a].size() > inst.adj[b].size();
        return a < b;
    });
    std::vector<int> best;
    if (n) best.push_back(order[0]);
    for (int i = 0; i < std::min(n, CLIQUE_STARTS); ++i) {
        const int start = order[i];
        std::vector<int> clique{start};
        std::vector<int> cand = inst.adj[start];
        while (!cand.empty()) {
            int v = -1, v_score = -1;
            for (int x : cand) {
                std::vector<int> common;
                std::set_intersection(inst.adj[x].begin(), inst.adj[x].end(), cand.begin(), cand.end(),
                                      std::back_inserter(common));
                const int score = static_cast<int>(common.size());
                if (score > v_score) { v = x; v_score = score; }  // cand is sorted: first max = lowest id
            }
            clique.push_back(v);
            std::vector<int> next;
            std::set_intersection(cand.begin(), cand.end(), inst.adj[v].begin(), inst.adj[v].end(),
                                  std::back_inserter(next));
            cand = std::move(next);
        }
        if (clique.size() > best.size()) best = clique;
    }
    return best;
}

// Max of the clique bound and the capacity bound ceil(total size / capacity).
inline int lower_bound_slots(const Instance& inst) {
    long long total = 0;
    for (int s : inst.sizes) total += s;
    const long long cap_bound = inst.capacity ? (total + inst.capacity - 1) / inst.capacity : 0;
    const long long clique = static_cast<long long>(greedy_clique(inst).size());
    return static_cast<int>(std::max({clique, cap_bound, inst.n_exams ? 1LL : 0LL}));
}

inline void write_result(const std::vector<int>& assignment, double runtime_s,
                         std::optional<long long> nodes, const std::string& status,
                         std::optional<long long> seed) {
    std::cout << "{\"assignment\": [";
    for (size_t i = 0; i < assignment.size(); ++i) std::cout << (i ? ", " : "") << assignment[i];
    std::cout << "], \"slots_used\": " << count_distinct(assignment);
    std::cout << ", \"runtime_s\": " << std::setprecision(9) << runtime_s;
    std::cout << ", \"nodes\": ";
    if (nodes) std::cout << *nodes; else std::cout << "null";
    std::cout << ", \"status\": \"" << status << "\", \"seed\": ";
    if (seed) std::cout << *seed; else std::cout << "null";
    std::cout << "}" << std::endl;
}

}  // namespace examsched
