#!/bin/sh
# Signs the app and uploads it to App Store Connect (TestFlight). Needs a Mac with Xcode and a paid Apple developer account.
# TEAM_ID    team ID of the account
# KEY_ID     ID of an App Store Connect API key with the role Admin
# ISSUER_ID  issuer ID of the key
# KEY_FILE   absolute path of the AuthKey_….p8 file. Never put it into the repository.
# BUILD      build number, higher than the last upload
set -e
: "${TEAM_ID:?}" "${KEY_ID:?}" "${ISSUER_ID:?}" "${KEY_FILE:?}" "${BUILD:?}"
cd "$(dirname "$0")"
out="${1:-$PWD/build}"
mkdir -p "$out"
auth() { xcodebuild "$@" -allowProvisioningUpdates -authenticationKeyPath "$KEY_FILE" \
    -authenticationKeyID "$KEY_ID" -authenticationKeyIssuerID "$ISSUER_ID"; }
auth archive -quiet -project PDFtoJob.xcodeproj -scheme PDFtoJob -destination "generic/platform=iOS" \
    -archivePath "$out/PDFtoJob.xcarchive" DEVELOPMENT_TEAM="$TEAM_ID" CURRENT_PROJECT_VERSION="$BUILD"
cat > "$out/export.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>method</key><string>app-store-connect</string>
<key>destination</key><string>upload</string>
<key>signingStyle</key><string>automatic</string>
<key>teamID</key><string>$TEAM_ID</string>
</dict></plist>
PLIST
auth -exportArchive -archivePath "$out/PDFtoJob.xcarchive" -exportPath "$out/export" -exportOptionsPlist "$out/export.plist"
