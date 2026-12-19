#!/bin/sh
# Signs the app for the App Store and uploads it to App Store Connect (TestFlight).
# Needs a Mac with Xcode, a paid Apple developer account and an app entry in App Store Connect.
# TEAM_ID    team ID of the account
# KEY_ID     ID of an App Store Connect API key with the role Admin
# ISSUER_ID  issuer ID of the key
# KEY_FILE   absolute path of the AuthKey_….p8 file. Never put it into the repository.
# BUILD      build number, higher than the last upload
# DEST       "upload" (default), or "export" to only write the signed file
set -e
: "${TEAM_ID:?}" "${KEY_ID:?}" "${ISSUER_ID:?}" "${KEY_FILE:?}" "${BUILD:?}"
cd "$(dirname "$0")"
out="${1:-$PWD/build}"
rm -rf "$out/PDFtoJob.xcarchive" "$out/export"
mkdir -p "$out"
# The archive is not signed: signing it here would need a registered iPhone. The export signs it.
xcodebuild archive -quiet -project PDFtoJob.xcodeproj -scheme PDFtoJob -destination "generic/platform=iOS" \
    -archivePath "$out/PDFtoJob.xcarchive" DEVELOPMENT_TEAM="$TEAM_ID" CURRENT_PROJECT_VERSION="$BUILD" CODE_SIGNING_ALLOWED=NO
cat > "$out/export.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>method</key><string>app-store-connect</string>
<key>destination</key><string>${DEST:-upload}</string>
<key>signingStyle</key><string>automatic</string>
<key>teamID</key><string>$TEAM_ID</string>
</dict></plist>
PLIST
xcodebuild -exportArchive -archivePath "$out/PDFtoJob.xcarchive" -exportPath "$out/export" \
    -exportOptionsPlist "$out/export.plist" -allowProvisioningUpdates \
    -authenticationKeyPath "$KEY_FILE" -authenticationKeyID "$KEY_ID" -authenticationKeyIssuerID "$ISSUER_ID"
