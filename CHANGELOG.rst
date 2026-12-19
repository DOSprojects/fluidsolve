=========
Changelog
=========

V0.5.0 (28/12/2023)
===================
Initial version.

- some simple calculations

V0.6.0 (16/09/2025)
===================
Reworked the basic version into a complete module.

- rework components
- generator class
- network calculations

V0.7.0 (30/09/2025)
===================
Minor fixes for first release.

- rework documentation
- fix release issues

V0.8.0 (16/04/2026)
===================
Huge refactor to support valves and other multiport components.

- refactoring
- rework documentation
- fix release issues

V0.9.0 (19/04/2026)
===================
Fixed linting errors.

V0.9.1 (26/04/2026)
===================
Some minor fixes and cosmetic changes.

V0.9.2 (28/04/2026)
===================
Fixed errors in the network calculation module.
Still not sure all issues are solved.
Main concern is the solver possibly not converging.

V0.9.3 (28/04/2026)
===================
fixing the release proces.

Unreleased
==========
- new module ``comp_double_wall``: components for the outer (annular) flow of double wall pipes
  (tube, bends, bypass outlet, hose and inlet), registered as ``DWTube``, ``DWBend``,
  ``DWBendLong``, ``DWOutlet``, ``DWInlet`` and ``DWHose`` for ``getComp``
- ``Comp_Appendage`` gets generic ``Aflow``, ``Dh`` and ``phi`` properties (circular defaults) used
  by the velocity, Reynolds and friction calculations, so subclasses can override the flow geometry
- fix ``Comp_Reverse`` ``copy``, ``deepcopy`` and ``clone`` (infinite recursion)
- ``calcQ`` always returns a non-negative flow (a negative guess could return the negative root)
- valves without a diameter ``D`` raise a clear ``ValueError`` when head is calculated and can be printed
- base ``Comp_Pump`` now scales its curve with ``speed`` (affinity laws), as the centrifugal pump already did
- ``calcOrifice`` tap position is now the ``taps`` argument (it previously collided with ``orifice``); debug prints removed from ``calcOrifice2``
- ``Medium`` accepts integer ``rho``, ``mu`` and ``k`` overrides
- ``calcK`` of all components now defaults ``sense`` to 1, consistent with ``calcH``
- ``Comp_PHE.calcK`` returned a negative coefficient; it is now positive
- ``str(Path)`` returned a malformed string; it is now ``Path "name": N Components``
- ``initFluidsolve`` only changes the arguments that are passed (it no longer resets the other defaults)
- ``registerAllComps(raiseerror=False)`` now honors its argument instead of raising on duplicates
- ``setDefaultMedium`` and ``setDefaultMaterial`` accept a name or an object (like ``initFluidsolve``) and reject other types
- ``Network.calcNetwork`` raises a clear error naming the unreachable nodes when the network is not connected
- ``Network.addComponents`` is atomic (a failing call leaves the network unchanged) and reports a wrong component type as ``ValueError``
- ``Network.networkValidationtoString`` returns ``'No loops in network'`` text instead of ``'Empty'`` when there are no loops
- ``Network.functionString`` no longer fails when the matrices are not initialized; unused ``Network._sortCycle`` removed
- ``Comp_PHE`` port loss now follows the source formula ``1.4 * Npasses * rho * v^2 / 2`` (it was ``1.4 * rho * v^2``, i.e. twice
  the source value for one pass); the correlations are documented in the class docstring
- plot axes with a fractional ``vstep`` no longer extend past ``vmax``; ``PlotQHcurve`` accepts a single pump, circuit or point as well as a list
- solver failures in ``calcQ``, ``Comp_Parallel``/``Comp_Parallel2`` ``calcH``, ``calcOperatingPoint`` and
  ``Network.calcNetwork`` now raise the new ``ConvergenceError`` instead of returning zeros with a warning
- fix ``KtoKv``, ``KtoCv``, ``CvtoKv`` and ``KvtoCv`` (wrong or failing results); the Kv/Cv/K
  functions now take a plain diameter in mm, as documented (it was read as m)


- ready for a V1.0.0?
