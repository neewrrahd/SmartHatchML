#include "candling_interlock.h"

#include <cstring>
#include <cstddef>

namespace SmartHatch {

namespace {
constexpr size_t REQUEST_ID_LENGTH = 32;

bool isLowerHexRequestId(const char* value) {
    if (value == nullptr || std::strlen(value) != REQUEST_ID_LENGTH) {
        return false;
    }

    for (size_t index = 0; index < REQUEST_ID_LENGTH; ++index) {
        const char character = value[index];
        const bool digit = character >= '0' && character <= '9';
        const bool lowerHex = character >= 'a' && character <= 'f';
        if (!digit && !lowerHex) {
            return false;
        }
    }

    return true;
}
}

CandlingInterlock::CandlingInterlock()
    : requestId_{0},
      revision_(0),
      hasRequest_(false),
      active_(false),
      synchronized_(false),
      serverAcknowledged_(false) {
}

bool CandlingInterlock::applyCommand(
    const char* requestId,
    uint32_t revision,
    bool inhibit,
    bool* stateChanged
) {
    if (stateChanged != nullptr) {
        *stateChanged = false;
    }

    if (!isLowerHexRequestId(requestId) || revision == 0) {
        invalidateAuthorization();
        return false;
    }

    if (!synchronized_) {
        std::memcpy(requestId_, requestId, REQUEST_ID_LENGTH + 1);
        revision_ = revision;
        hasRequest_ = true;
        active_ = inhibit;
        synchronized_ = true;
        serverAcknowledged_ = false;

        if (stateChanged != nullptr) {
            *stateChanged = true;
        }
        return true;
    }

    if (revision < revision_) {
        invalidateAuthorization();
        return false;
    }

    const bool sameRequest =
        hasRequest_ && std::strcmp(requestId_, requestId) == 0;

    if (revision == revision_) {
        // An identical poll is idempotent. Conflicting data for the same
        // revision is a protocol fault: latch the heater output OFF until a
        // newer, valid server revision is received.
        if (sameRequest && active_ == inhibit) {
            return true;
        }

        active_ = true;
        serverAcknowledged_ = false;
        if (stateChanged != nullptr) {
            *stateChanged = true;
        }
        return false;
    }

    // Never let an old/different request release the currently active latch.
    // The Pi increments the revision but retains the same request ID for the
    // explicit release transition.
    if (active_ && !inhibit && !sameRequest) {
        invalidateAuthorization();
        return false;
    }

    const bool changed =
        !sameRequest || active_ != inhibit || revision_ != revision;

    std::memcpy(requestId_, requestId, REQUEST_ID_LENGTH + 1);
    revision_ = revision;
    hasRequest_ = true;
    active_ = inhibit;
    synchronized_ = true;
    serverAcknowledged_ = false;

    if (stateChanged != nullptr) {
        *stateChanged = changed;
    }

    return true;
}

bool CandlingInterlock::isActive() const {
    // Fail closed after reset until the current server state is accepted and
    // the Raspberry Pi has confirmed the ESP32's acknowledgement.
    return !synchronized_ || !serverAcknowledged_ || active_;
}

bool CandlingInterlock::requestedInhibit() const {
    return active_;
}

bool CandlingInterlock::isSynchronized() const {
    return synchronized_;
}

bool CandlingInterlock::isServerAcknowledged() const {
    return serverAcknowledged_;
}

void CandlingInterlock::setServerAcknowledged(bool acknowledged) {
    serverAcknowledged_ = synchronized_ && acknowledged;
}

void CandlingInterlock::invalidateAuthorization() {
    // Preserve the high-water revision and requested state. Only a valid
    // server response plus a fresh acknowledgement may reopen the gate.
    serverAcknowledged_ = false;
}

bool CandlingInterlock::hasRequest() const {
    return hasRequest_;
}

uint32_t CandlingInterlock::revision() const {
    return revision_;
}

const char* CandlingInterlock::requestId() const {
    return hasRequest_ ? requestId_ : "";
}

}
