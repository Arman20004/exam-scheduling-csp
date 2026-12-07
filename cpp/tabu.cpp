// Incomplete solver, C++17 port of tabu.py: TabuCol-style tabu search with
// decreasing number of slots, starting from DSATUR.
//
// The random generator reproduces Python's random.Random (Mersenne Twister with
// the same seeding and the same random / randrange / choice / shuffle
// algorithms), so for the same seed this solver follows the same search as the
// Python one.
//
// Usage: tabu <instance> [--seed N] [--timeout S] [--max-iters-per-k N]
// Prints one JSON Result object on stdout.
#include <cstdlib>

#include "common.hpp"

using namespace examsched;

namespace {

constexpr double DEFAULT_TIMEOUT_S = 60.0;
constexpr long long DEFAULT_MAX_ITERS_PER_K = 100000;
constexpr int TENURE_RANGE = 10;             // random part of the tabu tenure
constexpr double TENURE_COST_FACTOR = 0.6;   // tenure grows with the current cost
constexpr long long TIME_CHECK_MASK = 0x3F;  // check the clock every 64 iterations

struct SearchTimeout {};

// Python-compatible Mersenne Twister (init_by_array seeding for a non-negative int).
class PyRandom {
public:
    explicit PyRandom(std::uint64_t seed) {
        std::vector<std::uint32_t> key;
        do { key.push_back(static_cast<std::uint32_t>(seed & 0xffffffffULL)); seed >>= 32; } while (seed);
        init_by_array(key);
    }
    // random(): 53-bit float in [0, 1)
    double random() {
        const std::uint32_t a = next() >> 5, b = next() >> 6;
        return (a * 67108864.0 + b) * (1.0 / 9007199254740992.0);
    }
    // randrange(n) for n >= 1, same rejection sampling as Python's _randbelow
    int below(int n) {
        int k = 0;
        for (int v = n; v; v >>= 1) ++k;
        std::uint32_t r = next() >> (32 - k);
        while (r >= static_cast<std::uint32_t>(n)) r = next() >> (32 - k);
        return static_cast<int>(r);
    }
    template <class T> const T& choice(const std::vector<T>& v) { return v[below(static_cast<int>(v.size()))]; }
    template <class T> void shuffle(std::vector<T>& v) {
        for (size_t i = v.size(); i-- > 1;) std::swap(v[i], v[below(static_cast<int>(i) + 1)]);
    }

private:
    static constexpr int N = 624, M = 397;
    std::uint32_t mt_[N];
    int idx_ = N;

    void init_genrand(std::uint32_t s) {
        mt_[0] = s;
        for (int i = 1; i < N; ++i) mt_[i] = 1812433253U * (mt_[i - 1] ^ (mt_[i - 1] >> 30)) + static_cast<std::uint32_t>(i);
        idx_ = N;
    }
    void init_by_array(const std::vector<std::uint32_t>& key) {
        init_genrand(19650218U);
        int i = 1, j = 0;
        const int len = static_cast<int>(key.size());
        for (int k = std::max(N, len); k; --k) {
            mt_[i] = (mt_[i] ^ ((mt_[i - 1] ^ (mt_[i - 1] >> 30)) * 1664525U)) + key[j] + static_cast<std::uint32_t>(j);
            ++i; ++j;
            if (i >= N) { mt_[0] = mt_[N - 1]; i = 1; }
            if (j >= len) j = 0;
        }
        for (int k = N - 1; k; --k) {
            mt_[i] = (mt_[i] ^ ((mt_[i - 1] ^ (mt_[i - 1] >> 30)) * 1566083941U)) - static_cast<std::uint32_t>(i);
            ++i;
            if (i >= N) { mt_[0] = mt_[N - 1]; i = 1; }
        }
        mt_[0] = 0x80000000U;
    }
    std::uint32_t next() {
        if (idx_ >= N) {
            for (int k = 0; k < N; ++k) {
                const std::uint32_t y = (mt_[k] & 0x80000000U) | (mt_[(k + 1) % N] & 0x7fffffffU);
                mt_[k] = mt_[(k + M) % N] ^ (y >> 1) ^ ((y & 1U) ? 0x9908b0dfU : 0U);
            }
            idx_ = 0;
        }
        std::uint32_t y = mt_[idx_++];
        y ^= y >> 11;
        y ^= (y << 7) & 0x9d2c5680U;
        y ^= (y << 15) & 0xefc60000U;
        y ^= y >> 18;
        return y;
    }
};

// Schedule over k slots that may violate H1 and H2, with incremental cost.
struct Coloring {
    const Instance& inst;
    int n, k;
    std::vector<int> slot;
    std::vector<int> gamma;  // gamma[e*k + t]: neighbors of e in slot t
    std::vector<long long> load;
    long long conflicts = 0, overload = 0, iters = 0;

    Coloring(const Instance& in, int slots, const std::vector<int>& assignment)
        : inst(in), n(in.n_exams), k(slots), slot(assignment), gamma(static_cast<size_t>(in.n_exams) * slots, 0),
          load(slots, 0) {
        for (int e = 0; e < n; ++e) {
            load[slot[e]] += inst.sizes[e];
            for (int f : inst.adj[e]) ++gamma[static_cast<size_t>(e) * k + slot[f]];
        }
        long long twice = 0;
        for (int e = 0; e < n; ++e) twice += gamma[static_cast<size_t>(e) * k + slot[e]];
        conflicts = twice / 2;
        for (long long l : load) overload += over(l);
    }

    long long over(long long l) const { return std::max(0LL, l - inst.capacity); }
    long long cost() const { return conflicts + overload; }
    int g(int e, int t) const { return gamma[static_cast<size_t>(e) * k + t]; }

    // Change in cost if exam e moves to slot b.
    long long delta(int e, int b) const {
        const int a = slot[e];
        const long long s = inst.sizes[e], la = load[a], lb = load[b];
        return (g(e, b) - g(e, a)) + over(la - s) - over(la) + over(lb + s) - over(lb);
    }

    void move(int e, int b) {
        const int a = slot[e];
        const long long s = inst.sizes[e];
        conflicts += g(e, b) - g(e, a);
        overload -= over(load[a]) + over(load[b]);
        load[a] -= s;
        load[b] += s;
        overload += over(load[a]) + over(load[b]);
        for (int f : inst.adj[e]) {
            --gamma[static_cast<size_t>(f) * k + a];
            ++gamma[static_cast<size_t>(f) * k + b];
        }
        slot[e] = b;
    }

    // Exams in a conflict or in an overloaded slot, in increasing id order.
    std::vector<int> candidates() const {
        std::vector<int> out;
        for (int e = 0; e < n; ++e)
            if (g(e, slot[e]) > 0 || load[slot[e]] > inst.capacity) out.push_back(e);
        return out;
    }
};

// Coloring with k slots: exams of the dropped slot go to their cheapest slot, in random order.
Coloring drop_last_slot(const Instance& inst, const std::vector<int>& assignment, int k, PyRandom& rng) {
    std::vector<int> displaced, start(assignment);
    for (int e = 0; e < inst.n_exams; ++e)
        if (assignment[e] >= k) { displaced.push_back(e); start[e] = 0; }
    Coloring col(inst, k, start);
    rng.shuffle(displaced);
    for (int e : displaced) {
        int best = -1;
        long long best_d = 0;
        double best_r = 0.0;
        for (int b = 0; b < k; ++b) {
            const long long d = col.delta(e, b);
            const double r = rng.random();
            if (best < 0 || d < best_d || (d == best_d && r < best_r)) { best = b; best_d = d; best_r = r; }
        }
        col.move(e, best);
    }
    return col;
}

// Fixed-K tabu search; true when a schedule with zero violations is reached.
bool tabu_attempt(Coloring& col, PyRandom& rng, Clock::time_point deadline, long long max_iters) {
    if (col.k < 2) return col.cost() == 0;
    std::vector<long long> tabu_until(static_cast<size_t>(col.n) * col.k, 0);
    long long best_cost = col.cost();
    for (long long it = 1; it <= max_iters; ++it) {
        if (col.cost() == 0) return true;
        ++col.iters;
        if ((col.iters & TIME_CHECK_MASK) == 0 && Clock::now() > deadline) throw SearchTimeout{};
        const std::vector<int> cands = col.candidates();
        long long best_delta = 0;
        std::vector<std::pair<int, int>> moves;
        for (int e : cands) {
            const int a = col.slot[e];
            for (int b = 0; b < col.k; ++b) {
                if (b == a) continue;
                const long long d = col.delta(e, b);
                if (tabu_until[static_cast<size_t>(e) * col.k + b] > it && col.cost() + d >= best_cost) continue;
                if (moves.empty() || d < best_delta) { best_delta = d; moves.assign(1, {e, b}); }
                else if (d == best_delta) moves.emplace_back(e, b);
            }
        }
        if (moves.empty()) {
            if (cands.empty()) return col.cost() == 0;
            const int e = rng.choice(cands);
            std::vector<int> others;
            for (int b = 0; b < col.k; ++b) if (b != col.slot[e]) others.push_back(b);
            moves.assign(1, {e, rng.choice(others)});
        }
        const auto [e, b] = rng.choice(moves);
        const int a = col.slot[e];
        col.move(e, b);
        const int tenure = rng.below(TENURE_RANGE) + static_cast<int>(TENURE_COST_FACTOR * static_cast<double>(col.cost()));
        tabu_until[static_cast<size_t>(e) * col.k + a] = it + 1 + tenure;
        best_cost = std::min(best_cost, col.cost());
    }
    return col.cost() == 0;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) {
        std::cerr << "usage: tabu <instance> [--seed N] [--timeout S] [--max-iters-per-k N]\n";
        return 2;
    }
    long long seed = 0, max_iters = DEFAULT_MAX_ITERS_PER_K;
    double timeout_s = DEFAULT_TIMEOUT_S;
    for (int i = 2; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--seed" && i + 1 < argc) seed = std::atoll(argv[++i]);
        else if (a == "--timeout" && i + 1 < argc) timeout_s = std::atof(argv[++i]);
        else if (a == "--max-iters-per-k" && i + 1 < argc) max_iters = std::atoll(argv[++i]);
        else { std::cerr << "unknown argument " << a << "\n"; return 2; }
    }
    if (seed < 0) { std::cerr << "seed must be non-negative\n"; return 2; }
    try {
        Instance inst = read_instance(argv[1]);
        const auto start = Clock::now();
        const auto deadline = start + std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(timeout_s));
        build_graph(inst);
        check_feasible(inst);
        PyRandom rng(static_cast<std::uint64_t>(seed));
        std::vector<int> best = dsatur(inst);
        int k = count_distinct(best);
        const int lb = lower_bound_slots(inst);
        long long iters = 0;
        std::string status = "FEASIBLE";
        while (k > lb) {
            Coloring col = drop_last_slot(inst, best, k - 1, rng);
            bool solved;
            try {
                solved = tabu_attempt(col, rng, deadline, max_iters);
            } catch (const SearchTimeout&) {
                iters += col.iters;
                status = "TIMEOUT";
                break;
            }
            iters += col.iters;
            if (!solved) break;
            best = compact_slots(col.slot);
            k = count_distinct(best);
        }
        if (k <= lb) status = "OPTIMAL";
        write_result(best, seconds_since(start), iters, status, seed);
    } catch (const std::exception& ex) {
        std::cerr << "error: " << ex.what() << "\n";
        return 2;
    }
    return 0;
}
