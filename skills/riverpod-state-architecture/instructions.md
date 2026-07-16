# Riverpod State Architecture

## Purpose
Design the Riverpod provider graph and repository seams so business logic is
testable without the widget tree, widgets only render, and every async
surface renders loading/data/empty/error by construction.

## Scope
In: provider graph design, provider type selection, repository injection,
AsyncValue discipline, ephemeral-vs-app state rulings, state testing.
Out: rendering efficiency (flutter-rendering-optimization), the HTTP client
and API types (consumed via repositories), navigation frameworks.

## Standards
Binding rules: FLT-4..7, FLT-11 (`knowledge/standards/flutter-standards.md`);
one state approach per app is the unforgivable-to-break rule (FLT-4);
Article X four-state discipline.

## Patterns
- **Layered provider graph, dependencies pointing down**:
  widgets → controllers/notifiers (decisions) → repositories (data) →
  clients (transport). Each layer a provider; wiring via `ref.watch` so the
  graph is explicit and overridable.
- **Provider type by job**: plain `Provider` for wiring/derived values;
  `FutureProvider`/`StreamProvider` for read paths (they produce
  `AsyncValue` for free); `(Async)NotifierProvider` where mutation +
  state transitions live. Family variants for parameterized resources
  (`invoiceProvider(id)`) with `autoDispose` as the default for
  screen-scoped state.
- **AsyncValue is the four-state carrier**: UI consumes
  `asyncValue.when(loading/error/data)` and the data branch handles empty
  explicitly — the four states are exhaustive by type, not by memory
  (FLT-7).
- **Repositories injected as interfaces**: abstract class + implementation
  provider; tests override the repository provider with a fake —
  `ProviderContainer(overrides: [...])` tests logic with no widgets
  (FLT-6, FLT-11).
- **Mutations invalidate declared dependents**: after a successful
  mutation, `ref.invalidate(...)` the read providers it stales — the
  invalidation map written with the mutation (same rule as the web's
  frontend-data-flow).
- **Ephemeral stays local**: text controllers, animations, transient
  toggles live in widget state; lifting them into providers is noise
  (FLT-4's second half).

## Anti-patterns
- Mixing paradigms — a Bloc here, setState-as-architecture there (FLT-4).
- Widgets importing repositories or `http` (FLT-5/6).
- `ref.read` inside `build` (misses updates) / `ref.watch` inside
  callbacks (rebuild storms) — read in callbacks, watch in build.
- God-notifiers owning a whole screen's unrelated concerns — one notifier
  per cohesive state machine.
- Swallowing `AsyncValue.error` into a generic snackbar with no recovery
  path — error states are designed (Article X).

## Templates
```dart
final invoiceRepositoryProvider = Provider<InvoiceRepository>(
  (ref) => HttpInvoiceRepository(ref.watch(apiClientProvider)),
);

final invoiceListProvider =
    AsyncNotifierProvider.autoDispose<InvoiceListNotifier, List<Invoice>>(
        InvoiceListNotifier.new);

class InvoiceListNotifier extends AutoDisposeAsyncNotifier<List<Invoice>> {
  @override
  Future<List<Invoice>> build() =>
      ref.watch(invoiceRepositoryProvider).listInvoices();

  Future<void> voidInvoice(int id) async {
    await ref.read(invoiceRepositoryProvider).voidInvoice(id);
    ref.invalidateSelf();                    // declared invalidation
  }
}
```
Widget test per async screen: override the repository, pump, assert all
four states (loading via pending future, error via throwing fake, empty via
[], data via fixture).

## Checklist
- [ ] Graph layers point one way; widgets contain zero decisions
- [ ] Provider types match jobs; autoDispose default for screen scope
- [ ] Every async consumer handles loading/error/empty/data (FLT-7)
- [ ] Repositories are interfaces with provider-override tests (FLT-11)
- [ ] Mutations carry their invalidation calls
- [ ] Ephemeral state stayed in widgets

## Validation
TEST_REPORT evidence: notifier tests via ProviderContainer overrides (no
widgets) + widget tests asserting the four states per screen; `flutter
analyze` clean; the mobile-build gate's build captured.

## Review
Judgment checks: draw the provider graph from the code — is it acyclic and
explainable in one sentence per edge? Could a new screen reuse the
repositories without touching notifiers? Does any provider outlive its
usefulness (missing autoDispose) or die too early (wrongly autoDisposed
cache)?

## Failure modes
- Rebuild storms → over-broad watches; narrow with select/granular
  providers, then hand rendering cost to flutter-rendering-optimization.
- State survives logout → app-scoped providers holding user data; scope
  them or invalidate on the auth boundary.
- Tests need a widget tree for pure logic → logic living in widgets; move
  it into the notifier where the container can reach it.
- Provider graph cycles → two notifiers watching each other; extract the
  shared dependency downward.
