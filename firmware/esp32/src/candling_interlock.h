#ifndef SMARTHATCH_CANDLING_INTERLOCK_H
#define SMARTHATCH_CANDLING_INTERLOCK_H

#include <stdint.h>

namespace SmartHatch {

// Persistent, revisioned heater-output inhibit synchronized with the
// Raspberry Pi. The inhibit has no local timeout. On every ESP32 boot the
// controller remains inhibited until it accepts the current server state and
// the Raspberry Pi confirms the acknowledgement for that exact revision.
class CandlingInterlock {
public:
    CandlingInterlock();

    // Apply protocol-v2 server state. Revisions must increase monotonically.
    // A release of an active inhibit must use the same request ID.
    bool applyCommand(
        const char* requestId,
        uint32_t revision,
        bool inhibit,
        bool* stateChanged = nullptr
    );

    // Effective output gate: true until synchronized and acknowledged,
    // or while a candling inhibit is active.
    bool isActive() const;

    // The server's desired inhibit state, excluding startup/ACK gating.
    bool requestedInhibit() const;

    bool isSynchronized() const;
    bool isServerAcknowledged() const;
    void setServerAcknowledged(bool acknowledged);

    // Revoke authorization without forgetting the last accepted revision.
    // This closes the output gate while preventing an older response from
    // being accepted as a fresh startup synchronization.
    void invalidateAuthorization();

    bool hasRequest() const;
    uint32_t revision() const;
    const char* requestId() const;

private:
    char requestId_[65];
    uint32_t revision_;
    bool hasRequest_;
    bool active_;
    bool synchronized_;
    bool serverAcknowledged_;
};

}

#endif
