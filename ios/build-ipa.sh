#!/bin/sh
# Builds PDF-to-Job.ipa for real iPhones without a signature. Needs a Mac with Xcode.
# iOS only starts signed apps: a tool such as Sideloadly or AltStore signs the file with your own Apple account.
set -e
cd "$(dirname "$0")"
out="${1:-$PWD/build}"
rm -rf "$out/Payload" "$out/PDF-to-Job.ipa"
mkdir -p "$out/Payload"
xcodebuild build -quiet -project PDFtoJob.xcodeproj -scheme PDFtoJob -configuration Release \
    -destination "generic/platform=iOS" -derivedDataPath "$out/derived" \
    CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY=""
cp -R "$out/derived/Build/Products/Release-iphoneos/PDFtoJob.app" "$out/Payload/"
(cd "$out" && zip -qry PDF-to-Job.ipa Payload)
rm -rf "$out/Payload"
echo "$out/PDF-to-Job.ipa"
