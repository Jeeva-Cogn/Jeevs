# Android Release Configuration

## Purpose
Engineer the Android side of a Flutter app deliberately: Gradle and AGP
configuration, flavors wired to environments, signing with keystores
outside the repository, R8 rules maintained, and store-track readiness.

## Scope
In: `android/` tree configuration, minSdk/targetSdk rulings, build flavors,
signing configs, R8/proguard, permissions declarations, versioning plumbing.
Out: store release *process* (release-orchestration owns tracks/promotion),
runtime performance (android-vitals-optimization), native code itself
(platform-channel-integration).

## Standards
Binding rules: FLT-10 (`knowledge/standards/flutter-standards.md`);
Constitution Article II — keystores are secrets
(`knowledge/dna/engineering-constitution.md`); REL-4 build-once
(`knowledge/standards/release-standards.md`); SDK-floor changes are Type 1ish
— record the ruling (`knowledge/dna/decision-framework.md`).

## Patterns
- **SDK floors as recorded decisions**: `minSdk` chosen from real user-base
  data and required APIs, written down with the reasoning; `targetSdk`
  tracks Play's annual requirement — treat the yearly bump as scheduled
  work, not a surprise.
- **Flavors = environments, dimension "env"**: `dev` / `staging` / `prod`
  with `applicationIdSuffix` (installable side-by-side) and per-flavor API
  endpoints via `resValue`/dart-define plumbing — no runtime "which
  backend" switches in release builds (FLT-10).
- **Signing from the environment**: `key.properties` (git-ignored) or CI
  env vars feed `signingConfigs.release`; the build fails loudly when
  absent rather than silently falling back to debug signing. Enroll in
  Play App Signing so the upload key is rotatable (REL-9's loss plan).
- **R8 on with rules maintained beside their deps**: `minifyEnabled true`,
  `shrinkResources true` for release; each keep-rule commented with the
  library and symptom it prevents — orphan rules get deleted when the dep
  goes.
- **Version plumbing from the release pipeline**: `versionName` = semver,
  `versionCode` monotonically derived (e.g. from CI run/number), never
  hand-edited (REL-1).
- **Permissions minimal and justified**: every `<uses-permission>` maps to
  a feature; runtime-permission flows live in app code, the manifest only
  declares.

## Anti-patterns
- Keystore or `key.properties` in the repo, ever (Article II) — a committed
  keystore is rotated, not deleted.
- Debug-signed "release" builds circulating for testing — that's what the
  internal track and dev flavor are for.
- `-dontobfuscate`/blanket `-keep class ** { *; }` to silence R8 — keeps
  everything, shrinks nothing, hides the real missing rule.
- Flavor drift: staging getting config prod never sees (REL-4 violated at
  the flavor level).
- Manifest permissions added "while debugging" and never removed.

## Templates
```kotlin
// android/app/build.gradle.kts (excerpts)
android {
  defaultConfig {
    minSdk = 26           // ADR-00NN: covers 97% of installed base; needs Keystore APIs
    targetSdk = 35        // Play requirement window
  }
  flavorDimensions += "env"
  productFlavors {
    create("dev")     { applicationIdSuffix = ".dev" }
    create("staging") { applicationIdSuffix = ".staging" }
    create("prod")    {}
  }
  signingConfigs {
    create("release") {
      // fails the build if unset — never falls back to debug keys
      storeFile = file(providers.gradleProperty("RELEASE_STORE_FILE").get())
      storePassword = providers.environmentVariable("RELEASE_STORE_PASSWORD").get()
      keyAlias = providers.environmentVariable("RELEASE_KEY_ALIAS").get()
      keyPassword = providers.environmentVariable("RELEASE_KEY_PASSWORD").get()
    }
  }
  buildTypes {
    release {
      isMinifyEnabled = true
      isShrinkResources = true
      signingConfig = signingConfigs.getByName("release")
      proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
    }
  }
}
```

## Checklist
- [ ] minSdk/targetSdk rulings recorded with reasons
- [ ] Flavors map 1:1 to environments; ids suffixed; endpoints wired
- [ ] Release signing sourced from env/secret store; absent = build failure
- [ ] Play App Signing enrolled; upload-key loss plan documented
- [ ] R8 enabled; every keep-rule attributed; release build exercised, not just built
- [ ] versionCode derived, monotonic, pipeline-stamped

## Validation
BUILD evidence: `flutter build appbundle --release --flavor prod` from a
clean checkout succeeds and the artifact is release-signed (verify with
`apksigner verify --print-certs` on the APK equivalent); the R8-processed
build smoke-run on device (obfuscation breaks at runtime, not compile time).

## Review
Judgment checks: can a new machine produce the exact release artifact from
README steps + provisioned secrets (REPO-1's "how to deploy")? Does any
flavor leak into another's config? What breaks on the next targetSdk bump —
is the delta list started?

## Failure modes
- Release crashes that debug never shows → R8 stripped a reflective path;
  the fix is the *attributed* keep rule, found via `missing_rules.txt`, not
  blanket keeps.
- versionCode collision on upload → hand-edited codes; derivation from the
  pipeline is the fix (REL-1).
- Lost upload key → Play App Signing enrollment is the difference between
  a support ticket and a new app listing; verify enrollment now, not then.
- Side-by-side installs clobbering each other → missing
  applicationIdSuffix on non-prod flavors.
