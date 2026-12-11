#ifndef SMARTHATCH_COMMAND_LEASE_H
#define SMARTHATCH_COMMAND_LEASE_H

#include <stdint.h>

namespace SmartHatch {

// A short-lived controller communication lease.
//
// The lease starts invalidated. Automatic commands and explicit Manual OFF
// commands can establish/re-establish it. Manual ON is accepted only after
// the controller has received an accepted non-heating command since startup,
// Wi-Fi loss, or lease expiration. This prevents a persisted Manual ON command
// from restarting heating after a communications interruption.
class ManualCommandLease {
public:
    ManualCommandLease();

    void invalidate();

    bool acceptCommand(
        bool manualMode,
        bool manualCommandOn,
        uint32_t nowMs,
        uint32_t leaseDurationMs
    );

    bool isValid(
        uint32_t nowMs,
        uint32_t leaseDurationMs
    );

    bool isInvalidated() const;

private:
    bool invalidated_;
    bool active_;
    uint32_t lastRefreshMs_;
};

}

#endif
