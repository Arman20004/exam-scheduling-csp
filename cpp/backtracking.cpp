// Exact solver, C++17 port of backtracking.py: MRV, degree tiebreak, forward
// checking, optional AC-3, symmetry breaking, branch and bound, node counter,
// timeout. Same search order as the Python solver, so node counts match.
//
// Usage: backtracking <instance> [--timeout S] [--seed N] [--no-mrv]
//        [--no-degree-tiebreak] [--no-forward-checking] [--ac3]
//        [--no-symmetry-breaking] [--no-branch-and-bound]
// Prints one JSON Result object on stdout.
//
// Slot domains are bitsets (bit t set: slot t still possible) stored as
// `words` 64-bit words per exam.
#include <cstdlib>
#include <cstring>

#include "common.hpp"

using namespace examsched;

namespace {

constexpr double DEFAULT_TIMEOUT_S = 60.0;
constexpr long long TIMEOUT_CHECK_MASK = 0xFF;  // check the clock every 256 nodes

struct Options {
    bool mrv = true;
    bool degree_tiebreak = true;
    bool forward_checking = true;
    bool ac3 = false;
    bool symmetry_breaking = true;
    bool branch_and_bound = true;
};

struct Timeout {};
struct Stop {};  // lower bound reached, or first solution in decision mode

// Bits below nbits within word w of a bitset.
inline u64 prefix_mask(int w, int nbits) {
    const int lo = 64 * w;
    if (nbits >= lo + 64) return ~0ULL;
    if (nbits <= lo) return 0;
    return (1ULL << (nbits - lo)) - 1;
}

class Search {
public:
    Search(const Instance& inst, const Options& opts, Clock::time_point deadline, int best_slots, int lb)
        : best_slots_(best_slots), inst_(inst), n_(inst.n_exams), opts_(opts),
          use_domains_(opts.forward_checking || opts.ac3), deadline_(deadline), lb_(lb) {
        words_ = std::max(1, (best_slots + 63) / 64);
        degree_.resize(n_);
        for (int e = 0; e < n_; ++e) degree_[e] = static_cast<int>(inst.adj[e].size());
        if (!opts.mrv) {
            order_.resize(n_);
            for (int e = 0; e < n_; ++e) order_[e] = e;
            if (opts.degree_tiebreak)
                std::sort(order_.begin(), order_.end(), [&](int a, int b) {
                    return degree_[a] != degree_[b] ? degree_[a] > degree_[b] : a < b;
                });
        }
        frame_.assign(static_cast<size_t>(n_ + 1) * words_, 0);
        scratch_.assign(words_, 0);
        reset(best_slots - 1);
    }

    // Clears the partial schedule and allows only slots 0..limit-1.
    void reset(int limit) {
        assign_.assign(n_, -1);
        load_.assign(std::max(limit, 1), 0);
        used_ = 0;
        limit_ = limit;
        doms_.assign(static_cast<size_t>(n_) * words_, 0);
        for (int e = 0; e < n_; ++e)
            for (int w = 0; w < words_; ++w) doms_[static_cast<size_t>(e) * words_ + w] = prefix_mask(w, limit);
        trail_vars_.clear();
        trail_data_.clear();
    }

    void dfs(int depth) {
        if (used_ > limit_) return;  // the bound shrank after a solution: partial schedule too wide
        ++nodes_;
        if (((nodes_ - 1) & TIMEOUT_CHECK_MASK) == 0 && Clock::now() > deadline_) throw Timeout{};
        if (depth == n_) { record(); return; }
        u64* buf = &frame_[static_cast<size_t>(depth) * words_];
        const int e = select(depth, buf);
        const int size = inst_.sizes[e];
        for (int w = 0; w < words_; ++w) {
            u64 m = buf[w];
            while (m) {
                const int t = 64 * w + ctz64(m);
                m &= m - 1;
                if (t >= limit_) return;  // higher slots are out of bound too
                const int prev_used = used_;
                const size_t trail_start = trail_vars_.size();
                assign_[e] = t;
                load_[t] += size;
                used_ = std::max(used_, t + 1);
                if (!use_domains_ || propagate(e, t)) dfs(depth + 1);
                undo_to(trail_start);
                used_ = prev_used;
                load_[t] -= size;
                assign_[e] = -1;
            }
        }
    }

    bool has_best = false;
    std::vector<int> best_assign;
    int best_slots_;
    long long nodes_ = 0;

private:
    const Instance& inst_;
    int n_;
    Options opts_;
    bool use_domains_;
    Clock::time_point deadline_;
    int lb_;
    int words_ = 1;
    std::vector<int> degree_, order_, assign_;
    std::vector<long long> load_;
    int used_ = 0;  // opened slots (max slot + 1)
    int limit_ = 0;  // only slots below this are allowed
    std::vector<u64> doms_, frame_, scratch_, trail_data_;
    std::vector<int> trail_vars_;

    // Slots allowed for e given assigned neighbors and capacity (no stored domains).
    void legal(int e, u64* out) const {
        for (int w = 0; w < words_; ++w) out[w] = prefix_mask(w, limit_);
        for (int f : inst_.adj[e]) {
            const int t = assign_[f];
            if (t >= 0) out[t / 64] &= ~(1ULL << (t % 64));
        }
        const int top = std::min<int>(used_, static_cast<int>(load_.size()));
        for (int t = 0; t < top; ++t)
            if (load_[t] + inst_.sizes[e] > inst_.capacity) out[t / 64] &= ~(1ULL << (t % 64));
    }

    // Branching domain of e: legal slots, restricted by symmetry breaking.
    void effective(int e, u64* out) const {
        if (use_domains_) {
            for (int w = 0; w < words_; ++w)
                out[w] = doms_[static_cast<size_t>(e) * words_ + w] & prefix_mask(w, limit_);
        } else {
            legal(e, out);
        }
        if (opts_.symmetry_breaking)
            for (int w = 0; w < words_; ++w) out[w] &= prefix_mask(w, used_ + 1);
    }

    int count(const u64* mask) const {
        int c = 0;
        for (int w = 0; w < words_; ++w) c += popcount64(mask[w]);
        return c;
    }

    // Picks the next exam and writes its branching domain to buf; empty means dead end.
    int select(int depth, u64* buf) {
        if (!opts_.mrv) {
            const int e = order_[depth];
            effective(e, buf);
            return e;
        }
        int best_e = -1, best_count = 0;
        for (int e = 0; e < n_; ++e) {
            if (assign_[e] >= 0) continue;
            effective(e, scratch_.data());
            const int c = count(scratch_.data());
            if (c == 0) {
                std::fill(buf, buf + words_, 0);
                return e;
            }
            const bool better = best_e < 0 || c < best_count ||
                                (opts_.degree_tiebreak && c == best_count && degree_[e] > degree_[best_e]);
            if (better) {
                best_e = e;
                best_count = c;
                std::copy(scratch_.begin(), scratch_.end(), buf);
            }
        }
        return best_e;
    }

    // Removes slot t from D(g); false on wipeout. Singletons are queued for AC-3.
    bool prune(int g, int t, std::vector<int>& queue) {
        u64* d = &doms_[static_cast<size_t>(g) * words_];
        const u64 bit = 1ULL << (t % 64);
        if (!(d[t / 64] & bit)) return true;
        trail_vars_.push_back(g);
        trail_data_.insert(trail_data_.end(), d, d + words_);
        d[t / 64] &= ~bit;
        int live = 0;
        for (int w = 0; w < words_ && live < 2; ++w) live += popcount64(d[w] & prefix_mask(w, limit_));
        if (live == 0) return false;
        if (opts_.ac3 && live == 1) queue.push_back(g);
        return true;
    }

    // Forward checking after e := t, then optional AC-3 on singleton domains.
    bool propagate(int e, int t) {
        std::vector<int> queue;
        for (int f : inst_.adj[e])
            if (assign_[f] < 0 && !prune(f, t, queue)) return false;
        const long long room = inst_.capacity - load_[t];
        for (int g = 0; g < n_; ++g)
            if (assign_[g] < 0 && inst_.sizes[g] > room && !prune(g, t, queue)) return false;
        while (!queue.empty()) {
            const int f = queue.back();
            queue.pop_back();
            if (assign_[f] >= 0) continue;
            int value = -1;
            for (int w = 0; w < words_ && value < 0; ++w) {
                const u64 live = doms_[static_cast<size_t>(f) * words_ + w] & prefix_mask(w, limit_);
                if (live) value = 64 * w + ctz64(live);
            }
            for (int g : inst_.adj[f])
                if (assign_[g] < 0 && !prune(g, value, queue)) return false;
        }
        return true;
    }

    void undo_to(size_t start) {
        while (trail_vars_.size() > start) {
            const int g = trail_vars_.back();
            trail_vars_.pop_back();
            const size_t from = trail_data_.size() - words_;
            std::copy(trail_data_.begin() + from, trail_data_.end(), doms_.begin() + static_cast<size_t>(g) * words_);
            trail_data_.resize(from);
        }
    }

    // Stores a complete schedule as the new incumbent and tightens the bound.
    void record() {
        const int slots = count_distinct(assign_);
        best_assign = assign_;
        has_best = true;
        best_slots_ = slots;
        if (slots <= lb_) throw Stop{};
        if (!opts_.branch_and_bound) throw Stop{};
        limit_ = slots - 1;
    }
};

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) {
        std::cerr << "usage: backtracking <instance> [--timeout S] [--seed N] [flags]\n";
        return 2;
    }
    Options opts;
    double timeout_s = DEFAULT_TIMEOUT_S;
    std::optional<long long> seed;
    for (int i = 2; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--timeout" && i + 1 < argc) timeout_s = std::atof(argv[++i]);
        else if (a == "--seed" && i + 1 < argc) seed = std::atoll(argv[++i]);
        else if (a == "--no-mrv") opts.mrv = false;
        else if (a == "--no-degree-tiebreak") opts.degree_tiebreak = false;
        else if (a == "--no-forward-checking") opts.forward_checking = false;
        else if (a == "--ac3") opts.ac3 = true;
        else if (a == "--no-symmetry-breaking") opts.symmetry_breaking = false;
        else if (a == "--no-branch-and-bound") opts.branch_and_bound = false;
        else { std::cerr << "unknown argument " << a << "\n"; return 2; }
    }
    try {
        Instance inst = read_instance(argv[1]);
        const auto start = Clock::now();
        build_graph(inst);
        check_feasible(inst);
        std::vector<int> best_assign = dsatur(inst);
        int best_slots = count_distinct(best_assign);
        const int lb = lower_bound_slots(inst);
        long long nodes = 0;
        std::string status = "OPTIMAL";
        if (best_slots > lb) {
            const auto deadline = start + std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(timeout_s));
            Search search(inst, opts, deadline, best_slots, lb);
            try {
                while (true) {
                    try {
                        search.dfs(0);
                        break;  // search space exhausted: the best schedule found is optimal
                    } catch (const Stop&) {
                        if (search.best_slots_ <= lb || opts.branch_and_bound) break;
                        search.reset(search.best_slots_ - 1);  // decision mode: restart with tighter K
                    }
                }
            } catch (const Timeout&) {
                status = "TIMEOUT";
            }
            if (search.has_best) { best_assign = search.best_assign; best_slots = search.best_slots_; }
            nodes = search.nodes_;
        }
        write_result(compact_slots(best_assign), seconds_since(start), nodes, status, seed);
    } catch (const std::exception& ex) {
        std::cerr << "error: " << ex.what() << "\n";
        return 2;
    }
    return 0;
}
