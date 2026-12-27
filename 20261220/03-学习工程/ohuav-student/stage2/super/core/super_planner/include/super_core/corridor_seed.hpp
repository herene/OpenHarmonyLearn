#pragma once

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <sstream>
#include <string>

namespace super_planner {
struct GuideStats {
    std::size_t points;
    std::size_t stamps;
    double max_gap;
};

template<class Path>
GuideStats guideStats(const Path &path, std::size_t stamps) {
    double gap = 0;
    for (std::size_t i = 1; i < path.size(); ++i)
        gap = std::max(gap, (path[i] - path[i - 1]).norm());
    return {path.size(), stamps, gap};
}

// A failed seed invalidates this attempt only. Never publish a partial corridor.
template<class Path, class LineFree, class Warn>
bool selectCorridorSeed(const Path &path, int first, int &second, double limit,
                        const GuideStats &before, std::size_t stamps,
                        LineFree line_free, Warn warn) {
    second = first;
    for (int j = first + 1; j < static_cast<int>(path.size()); ++j) {
        if (!line_free(path[first], path[j])) {
            second = j - 1;
            if (second - 1 > first) --second;
            break;
        }
        second = j;
    }
    const bool forced = second == first && second + 1 < static_cast<int>(path.size());
    if (forced) ++second;

    const auto &a = path[first];
    const auto &b = path[second];
    const double length = (a - b).norm();
    if (length <= limit && std::isfinite(length)) return true;
    const bool accepted = std::isfinite(length) && length <= limit * 1.5;
    // The grid check can admit slightly longer lines. Limit observations only.
    if (accepted) {
        using Clock = std::chrono::steady_clock;
        static thread_local Clock::time_point next_log{};
        const auto now = Clock::now();
        if (now < next_log) return true;
        next_log = now + std::chrono::seconds(1);
    }

    const auto after = guideStats(path, stamps);
    std::ostringstream log;
    log.precision(17);
    log << (accepted ? "[SUPER] corridor_seed_observed reason=above_nominal" :
            "[SUPER] corridor_seed_rejected reason=")
        << (accepted ? "" : (std::isfinite(length) ? "seed_line_too_long" : "nonfinite_length"))
        << " selection=" << (second == first + 1 ? "adjacent" : "spanning")
        << " forced=" << forced << " first=" << first << " second=" << second
        << " skipped=" << std::max(0, second - first - 1)
        << " start=(" << a[0] << "," << a[1] << "," << a[2] << ")"
        << " end=(" << b[0] << "," << b[1] << "," << b[2] << ")"
        << " length_m=" << length << " limit_m=" << limit << " threshold_m=" << limit * 1.5
        << " before_points=" << before.points << " before_stamps=" << before.stamps
        << " before_max_gap_m=" << before.max_gap
        << " after_points=" << after.points << " after_stamps=" << after.stamps
        << " after_max_gap_m=" << after.max_gap << (accepted ? " result=ACCEPTED" : " result=FAILED");
    warn(log.str());
    return accepted;
}
}  // namespace super_planner
