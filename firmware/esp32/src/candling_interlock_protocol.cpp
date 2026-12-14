#include "candling_interlock_protocol.h"

#include <cstddef>
#include <cstring>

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

bool validateCandlingInterlockResponse(
    const CandlingInterlockResponseFields& fields,
    const char* expectedDeviceId,
    uint32_t expectedProtocolVersion,
    ValidatedCandlingInterlockState* validated
) {
    if (validated == nullptr || expectedDeviceId == nullptr ||
        expectedDeviceId[0] == '\0') {
        return false;
    }

    if (
        !fields.present ||
        !fields.protocolVersionValid ||
        fields.protocolVersion != expectedProtocolVersion ||
        !fields.requestIdValid ||
        !isLowerHexRequestId(fields.requestId) ||
        !fields.revisionValid ||
        fields.revision == 0 ||
        !fields.inhibitValid
    ) {
        return false;
    }

    validated->requestId = fields.requestId;
    validated->revision = fields.revision;
    validated->inhibit = fields.inhibit;
    validated->acknowledgementMatches = false;

    // The acknowledgement fields are optional while acknowledged is false:
    // the Raspberry Pi serializes their database values as null until it has
    // accepted the ESP32's POST. If acknowledged is true, every field must
    // have the correct type and match this exact desired state.
    if (!fields.acknowledgedValid || !fields.acknowledged) {
        return true;
    }

    validated->acknowledgementMatches =
        fields.acknowledgedRequestIdValid &&
        fields.acknowledgedRequestId != nullptr &&
        std::strcmp(fields.acknowledgedRequestId, fields.requestId) == 0 &&
        fields.acknowledgedRevisionValid &&
        fields.acknowledgedRevision == fields.revision &&
        fields.acknowledgedInhibitValid &&
        fields.acknowledgedInhibit == fields.inhibit &&
        fields.acknowledgedDeviceIdValid &&
        fields.acknowledgedDeviceId != nullptr &&
        std::strcmp(fields.acknowledgedDeviceId, expectedDeviceId) == 0;

    return true;
}

}
