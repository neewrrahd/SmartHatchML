#include "candling_interlock.h"

#include <cstring>
#include <cstddef>

namespace SmartHatch {

namespace {
constexpr uint32_t MIN_LEASE_MS = 1000UL;
constexpr uint32_t MAX_LEASE_MS = 120000UL;
constexpr size_t MAX_REQUEST_ID_LENGTH = 64;
}

CandlingInterlock::CandlingInterlock()
    : requestId_{0},
      hasRequest_(false),
      active_(false),
      lastRefreshMs_(0),
      leaseDurationMs_(0) {
}

bool CandlingInterlock::applyCommand(
    const char* requestId,
    bool inhibit,
    uint32_t nowMs,
    uint32_t leaseDurationMs,
    bool* stateChanged
) {
    if (stateChanged != nullptr) {
        *stateChanged = false;
    }

    if (requestId == nullptr) {
        return false;
    }

    const size_t length = std::strlen(requestId);
    if (length == 0 || length > MAX_REQUEST_ID_LENGTH) {
        return false;
    }

    if (leaseDurationMs < MIN_LEASE_MS || leaseDurationMs > MAX_LEASE_MS) {
        return false;
    }

    // Expire the previous request before comparing the incoming state.
    update(nowMs);

    const bool requestChanged =
        !hasRequest_ || std::strcmp(requestId_, requestId) != 0;
    const bool inhibitChanged = active_ != inhibit;

    if (requestChanged) {
        std::memcpy(requestId_, requestId, length + 1);
        hasRequest_ = true;
    }

    active_ = inhibit;

    if (inhibit) {
        lastRefreshMs_ = nowMs;
        leaseDurationMs_ = leaseDurationMs;
    } else {
        lastRefreshMs_ = 0;
        leaseDurationMs_ = 0;
    }

    if (stateChanged != nullptr) {
        *stateChanged = requestChanged || inhibitChanged;
    }

    return true;
}

bool CandlingInterlock::update(uint32_t nowMs) {
    if (!active_) {
        return false;
    }

    // Unsigned subtraction safely handles millis() rollover.
    if (static_cast<uint32_t>(nowMs - lastRefreshMs_) <= leaseDurationMs_) {
        return false;
    }

    active_ = false;
    lastRefreshMs_ = 0;
    leaseDurationMs_ = 0;
    return true;
}

bool CandlingInterlock::isActive(uint32_t nowMs) {
    update(nowMs);
    return active_;
}

bool CandlingInterlock::isActive() const {
    return active_;
}

bool CandlingInterlock::hasRequest() const {
    return hasRequest_;
}

const char* CandlingInterlock::requestId() const {
    return hasRequest_ ? requestId_ : "";
}

}
