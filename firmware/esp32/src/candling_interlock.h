#ifndef SMARTHATCH_CANDLING_INTERLOCK_H
#define SMARTHATCH_CANDLING_INTERLOCK_H

#include <stdint.h>

namespace SmartHatch {

// A short-lived, independent heater-output inhibit controlled by the
// Raspberry Pi. It does not modify thermostat mode, setpoint, hysteresis,
// or the manual command lease.
class CandlingInterlock {
public:
    CandlingInterlock();

    // Apply a server command. Returns false for invalid input. When accepted,
    // stateChanged reports whether the request ID or inhibit state changed.
    // Repeated active commands renew the local lease.
    bool applyCommand(
        const char* requestId,
        bool inhibit,
        uint32_t nowMs,
        uint32_t leaseDurationMs,
        bool* stateChanged = nullptr
    );

    // Expire an active inhibit when its local communication lease elapses.
    // Returns true only when expiration changed the state.
    bool update(uint32_t nowMs);

    bool isActive(uint32_t nowMs);
    bool isActive() const;
    bool hasRequest() const;
    const char* requestId() const;

private:
    char requestId_[65];
    bool hasRequest_;
    bool active_;
    uint32_t lastRefreshMs_;
    uint32_t leaseDurationMs_;
};

}

#endif
