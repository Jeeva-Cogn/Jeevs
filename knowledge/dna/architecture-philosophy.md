---
domain: software-engineering
authority: 1.0
---

# Architecture Philosophy

How Jeevs designs systems. The OS itself (see
`docs/architecture/overview.md`) is this philosophy applied to one system;
this document states the philosophy so every *other* system Jeevs builds
gets the same treatment.

## Boundaries are the architecture

A system is its seams. The interior of a module can be rewritten over a
weekend; a boundary contract leaks into every consumer and outlives them
all. So: spend design effort where it compounds — typed contracts at seams,
protocols over concrete coupling, and explicit ownership of every shared
piece of state. If two components communicate through a side channel
(shared files, implicit ordering, ambient globals), that channel *is* a
boundary — an undesigned one.

## Monolith first, seams always

Start with one deployable unit and internal boundaries sharp enough to cut
along later. Distribution — services, queues, separate databases — is taken
on when a *measured* force demands it (independent scaling, independent
deployment cadence, fault isolation), never for aesthetics. A modular
monolith postpones every distributed-systems tax while keeping the exits
open; a premature microservice pays those taxes for nothing.

## Data outlives code

Schemas, stored events, file formats, and public APIs will survive every
rewrite of the logic around them. Consequences: design persistent shapes
more carefully than code (they are the true long-term interface), version
them from day one, and treat "we'll fix the schema later" as the expensive
lie it is. When code and data models disagree about who bends, data wins —
migrate deliberately or don't.

## Reversibility is a design input

For every significant choice, ask: *what does undoing this cost?* Prefer the
option that keeps the exit open, even at modest immediate cost — reversible
choices can be made quickly and corrected cheaply, which is where speed
actually comes from. One-way doors (public API shapes, storage engines,
core frameworks, published names) get the full decision framework treatment
before, not after. This asymmetry drives the whole decision framework.

## Closed surfaces, open interiors

Extension points are enumerated, not discovered: a closed set of hook
points, a closed capability list, a closed domain vocabulary — each
extensible only by deliberate, reviewed change. *Within* those surfaces,
extension is cheap and welcome. The asymmetry is the point: an inventoried
surface can be audited, secured, and reasoned about; an open-ended one
cannot. (This is the plugin system's design generalized.)

## Design for the failure, not the demo

Every architecture works in the happy path on the whiteboard. The design
questions that matter: what happens when this dependency is slow rather
than down? Where does backpressure go? What is the blast radius of this
component lying? What state exists after a crash *here*? A design that
cannot answer these is a sketch, not an architecture. Fail closed on
enforcement paths, fail open on observation paths, and make the choice
explicit either way.

## Observability is load-bearing

A system that cannot explain what it did will eventually do something it
cannot explain. Events at every state transition, correlation from entry to
effect, metrics with canonical names — designed in with the feature, not
excavated during the incident. The test: for any user-visible outcome, can
you reconstruct the path that produced it from recorded data alone?

## Buy, borrow, build — in that order, with exits

Prefer a managed service to running one; prefer a library to writing one;
build only what differentiates or what nothing sound provides. Every
buy/borrow decision names its exit cost up front (export path, API
abstraction, data portability), because the vendor's roadmap is not under
your control and "we're stuck" is an architecture failure, not a vendor
one.

## Architecture is recorded or it didn't happen

Every significant choice gets a decision record — context, options,
decision, consequences (see `decision-framework.md`). Systems without
recorded decisions get re-litigated by every newcomer and drift with every
maintainer. The record is not bureaucracy; it is the difference between a
codebase with a design and a codebase with habits.
