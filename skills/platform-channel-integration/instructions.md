# Platform Channel Integration

## Purpose
Bridge Dart and native code so type mismatches fail loudly at the boundary,
native work never blocks the platform thread, and the app can fake the
native capability in tests.

## Scope
In: MethodChannel/EventChannel design, typed codecs, Kotlin-side threading,
error propagation, plugin-vs-custom-channel rulings.
Out: the native feature's own logic (Android specialists), Android build
config for the native module (android-release-config).

## Standards
Binding rules: FLT-2 null-safety escape-hatch rules,
FLT-6 fakeable-interface rule (`knowledge/standards/flutter-standards.md`);
SEC-5 boundary validation — native responses are external input
(`knowledge/standards/security-standards.md`); coding-philosophy: errors are
part of the interface.

## Patterns
- **Maintained plugin first**: a custom channel is justified only when no
  maintained plugin covers the need (REPO-7 vetting applies); record the
  ruling.
- **One Dart interface in front of every channel**: the app depends on
  `abstract class BiometricGateway`; the channel implementation is one of
  its implementations, a fake is another — tests never touch channels
  (FLT-6).
- **Typed decode at the boundary**: channel payloads are maps by nature;
  decode immediately into typed Dart objects with explicit failure on
  missing/mistyped fields — an untyped map never travels inward (the
  parse-don't-cast rule, native edition).
- **Namespaced channel + versioned method names**:
  `com.jeevs.app/biometrics`, methods like `authenticate#1` — the version
  suffix makes breaking native changes additive (MIG-9 thinking).
- **Kotlin side off the main thread for blocking work**: the handler is
  invoked on the platform thread; dispatch blocking work to a coroutine/
  executor and post the result back — reply exactly once per call.
- **Errors as a contract**: native failures map to a closed set of error
  codes (`PlatformException.code`) that the Dart interface translates to
  typed domain errors; "something failed" is not a code.

## Anti-patterns
- Business logic in the channel layer on either side — channels transport.
- Blocking the Android main thread in the handler (ANR by design).
- Replying twice / not replying on an error path — both corrupt the call
  state; every path replies exactly once.
- Sending platform types (Uri, Bitmap) instead of primitives/bytes the
  standard codec defines.
- Silent `null` returns for failures — errors travel as errors.

## Templates
```dart
class ChannelBiometricGateway implements BiometricGateway {
  static const _channel = MethodChannel('com.jeevs.app/biometrics');

  @override
  Future<AuthResult> authenticate(String reason) async {
    try {
      final raw = await _channel.invokeMethod<Map<Object?, Object?>>(
          'authenticate#1', {'reason': reason});
      return AuthResult.fromChannel(raw);   // typed decode; throws on shape drift
    } on PlatformException catch (e) {
      throw BiometricError.fromCode(e.code, e.message);
    }
  }
}
```
```kotlin
channel.setMethodCallHandler { call, result ->
  when (call.method) {
    "authenticate#1" -> scope.launch {           // off the platform thread
      runCatching { biometrics.authenticate(call.argument("reason")!!) }
        .onSuccess { result.success(it.toMap()) }
        .onFailure { result.error("AUTH_FAILED", it.message, null) }
    }
    else -> result.notImplemented()
  }
}
```

## Checklist
- [ ] Plugin-vs-custom ruling recorded with the vetting
- [ ] Dart interface + fake exist; app code channel-free
- [ ] Payloads decoded to typed objects immediately, both directions
- [ ] Error codes form a closed, translated set
- [ ] Native handler never blocks the platform thread; replies exactly once
- [ ] Channel/method names namespaced and versioned

## Validation
TEST_REPORT evidence: Dart-side tests over the interface with the fake, and
decode tests with malformed payloads; an integration test exercising the
real channel on the target platform (device/emulator) captured for the
mobile-build gate.

## Review
Judgment checks: what happens when the native side throws, times out, or
the activity is recreated mid-call — is each path a typed error? Could the
native method change shape without the Dart decode catching it? Is anything
crossing the boundary that a codec doesn't define?

## Failure modes
- ANR reports → blocking handler; move to coroutine, reply asynchronously.
- Shape drift crashes after a native update → decode was permissive;
  strict decode turns it into one typed error at the boundary.
- MissingPluginException in tests/background isolates → tests use the fake;
  background isolates need explicit channel registration or a redesign.
- Double-reply crash on error paths → single-exit reply discipline in the
  handler template.
