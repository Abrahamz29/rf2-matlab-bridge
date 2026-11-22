# Prepared bristle state dispatcher

`runtime_bristle_dispatch.py` connects the separately evidenced activation,
sticking and sliding helpers. BristleState carries native code0/1/2, world
anchor, two-component direction history and exact float32 micro-history.
Unknown packed code3 is explicitly unsupported. The basis is supplied by
the caller and is never reconstructed with an assumed cross-product order.

The caller supplies prepared current history and area-weighted effective load,
common geometric/material inputs, and activation-only inputs. A transition
provider is invoked only on1→2 or2→1; it receives the current binary64 history,
old stored float32 history and normal load and must return PreparedLoadUpdate.
This allows the proven transition_load helper to be used without inventing
kinetic/static producer values. Unused branch dictionaries need no placeholder
values, and unused providers are never called. The native RSQRTSS callback is
required only when kinetic evaluation occurs.

State0 uses activation and remains state1 even after its force clamp. State1
uses the existing threshold trial; failure retains its damping power while
transitioning to kinetic force, newly saved direction history and state2.
State2 retains sliding power only for positive direction dot; reversal returns
to state1 with the native direction-history retention and clamp behavior.
The dispatcher stores the resulting micro-history as float32 and exposes all
helper stages, forces, torque, damping power and unscaled sliding power.

A nonpositive established-contact effective load returns an explicit outer
contact-management requirement and no force/state mutation. It does not
pretend to implement the native contact deletion/separation branches. Thermal
pre/post phases remain separate around this dispatcher; the state-dependent
history/pressure preparation between them remains caller-owned. No table or
coefficient defaults are introduced.

Four tests cover a numerical activation→stick→slide→continued-slide→reversal
chain, damping/sliding power distinctions, transition-provider call order,
history retention, unused-provider isolation, unsupported states and the
prepared geometry→activation basis interface. This last check explicitly
supplies contact admission and does not implement collision detection. The
kinetic test callback is a labelled deterministic test double, not a hardware
accuracy assertion; native_sse provides the separately tested real primitive.
Source evidence and hashes are shared with runtime_bristle_trial_sources.json
and the activation/sliding notes. Native complete-contact trajectory parity
and packed two-bristle contact orchestration remain open.
