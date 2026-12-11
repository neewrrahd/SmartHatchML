#include "command_lease.h"

namespace SmartHatch {

ManualCommandLease::ManualCommandLease()
    : invalidated_(true),
      active_(false),
      lastRefreshMs_(0) {
}

void ManualCommandLease::invalidate() {
    invalidated_ = true;
    active_ = false;
}

bool ManualCommandLease::acceptCommand(
    bool manualMode,
    bool manualCommandOn,
    uint32_t nowMs,
    uint32_t leaseDurationMs
) {
    // Expire an old lease before deciding whether this response may renew it.
    isValid(nowMs, leaseDurationMs);

    // A Manual ON command cannot clear a safety invalidation. The controller
    // must first accept Manual OFF (or Automatic mode), then a later Manual ON
    // command can be accepted as a fresh operator action.
    if (manualMode && manualCommandOn && invalidated_) {
        return false;
    }

    invalidated_ = false;
    active_ = true;
    lastRefreshMs_ = nowMs;

    return true;
}

bool ManualCommandLease::isValid(
    uint32_t nowMs,
    uint32_t leaseDurationMs
) {
    if (invalidated_ || !active_) {
        return false;
    }

    // Unsigned subtraction is safe across the 32-bit millis() rollover.
    if (static_cast<uint32_t>(nowMs - lastRefreshMs_) > leaseDurationMs) {
        invalidate();
        return false;
    }

    return true;
}

bool ManualCommandLease::isInvalidated() const {
    return invalidated_;
}

}
