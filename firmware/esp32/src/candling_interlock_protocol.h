#ifndef SMARTHATCH_CANDLING_INTERLOCK_PROTOCOL_H
#define SMARTHATCH_CANDLING_INTERLOCK_PROTOCOL_H

#include <stdint.h>

namespace SmartHatch {

// A type-checked, allocation-free representation of the fields extracted
// from the Raspberry Pi JSON response. The JSON adapter remains in main.cpp;
// this validator is independent and can be exercised by the Unity tests.
struct CandlingInterlockResponseFields {
    bool present;

    bool protocolVersionValid;
    uint32_t protocolVersion;

    bool requestIdValid;
    const char* requestId;

    bool revisionValid;
    uint32_t revision;

    bool inhibitValid;
    bool inhibit;

    bool acknowledgedValid;
    bool acknowledged;

    bool acknowledgedRequestIdValid;
    const char* acknowledgedRequestId;

    bool acknowledgedRevisionValid;
    uint32_t acknowledgedRevision;

    bool acknowledgedInhibitValid;
    bool acknowledgedInhibit;

    bool acknowledgedDeviceIdValid;
    const char* acknowledgedDeviceId;
};

struct ValidatedCandlingInterlockState {
    const char* requestId;
    uint32_t revision;
    bool inhibit;
    bool acknowledgementMatches;
};

// Returns true only when the desired interlock state is complete and valid.
// An absent/malformed acknowledgement does not invalidate an otherwise valid
// desired state; it simply leaves acknowledgementMatches false so the ESP32
// must post a fresh acknowledgement and wait for a matching server response.
bool validateCandlingInterlockResponse(
    const CandlingInterlockResponseFields& fields,
    const char* expectedDeviceId,
    uint32_t expectedProtocolVersion,
    ValidatedCandlingInterlockState* validated
);

}

#endif
