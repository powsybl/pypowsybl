Running an optimal power flow
=============================

.. warning::

    The OPF implementation is currently a beta feature. Its API and behavior may change in future versions.

.. currentmodule:: pypowsybl.opf

.. testsetup:: *

    import pypowsybl.network as n
    import pypowsybl.opf as opf

You can use the module :mod:`pypowsybl.opf` to run optimal power flow calculations.

A standard load flow solves for branch flows and bus voltages from specified set points, such as generator active power and voltage targets. Optimal Power Flow (OPF) searches for the best operating point for a given objective, while satisfying the power-flow equations and operational constraints modeled by the OPF implementation.

OPF follows PowSyBl/IIDM conventions for signs and units.

In AC/DC mode, OPF solves a coupled model with AC buses, detailed DC nodes and lines, and voltage source converters (VSCs) linking the AC and DC sides.

For the complete description of the classes and functions, see the :doc:`OPF API reference </reference/opf>`.


Running an OPF
--------------

Start by importing the network and OPF modules:

.. code-block:: python

    import pypowsybl.network as n
    import pypowsybl.opf as opf

Create a network, choose a problem, and run it:

.. code-block:: python

    network = n.create_ieee14()

    result = opf.run(network, opf.catalog.loadflow())

    if not result.converged:
        raise RuntimeError(f"OPF did not converge: {result.status}")

:func:`run` takes the network, the problem to solve, and optionally the solve parameters and the settings.

It works on copies of the problem and the parameters. Settings are immutable.


Predefined problems
-------------------

The module ``opf.catalog`` builds predefined problems. Each call returns a new :class:`OpfProblem`, which can be changed
before running it.

.. list-table::
   :header-rows: 1

   * - Problem
     - What it solves
   * - ``catalog.loadflow()``
     - Keeps every control of the units as close as possible to its
       setpoint, with a quadratic penalty on the deviation.
   * - ``catalog.redispatching()``
     - Enforces the permanent current limits of lines, at the lowest deviation of the active power and voltage of
       generators and VSC converter stations from their setpoints.
   * - ``catalog.dc_loss_minimization()``
     - Minimizes the losses of the DC subnetworks.


Describing a problem
--------------------

An :class:`OpfProblem` has five parts:

- ``cost_function``: what is minimized besides the control penalties, or ``None``;
- ``controls``: for each control, how it is treated;
- ``limits``: which limits are enforced, and fallbacks for limits the network does not give;
- ``model``: which network equations are solved;
- ``checks``: checks of the network run before the solve, in the order of the list. Empty by default; the
  predefined problems carry the checks of :func:`checks.default_checks`.

Controls
~~~~~~~~

Controls are rules per element family, keyed by a :class:`Target`: an element family and a :class:`Quantity`.
The quantities that are controls are:

- for generators, batteries and VSC converter stations: ``ACTIVE_POWER`` and ``VOLTAGE``;
- for voltage source converters: ``ACTIVE_POWER``, ``DC_VOLTAGE``, ``VOLTAGE`` and ``REACTIVE_POWER``, one per setpoint
  (see below).

Each control is given one of these treatments:

- :class:`Penalized`: the control stays near its setpoint. The deviation ``delta`` from the setpoint (in p.u.) adds
  ``linear * delta + quadratic * delta**2`` to the objective. The linear term is signed;
- :class:`Variable`: the control is free within its limits, without penalty;
- :class:`Fixed`: the control is held at its setpoint by an equality. Accepted on voltage source converters only.

A control missing from the problem is free, as with :class:`Variable`.

For generators, batteries and VSC converter stations, the elements that carry a control are:

- active power: connected generators and batteries, rectifier VSC converter stations;
- voltage: elements with ``voltage_regulator_on``, on the bus they are connected to.

.. note::

    A network with batteries cannot be solved for now: running an OPF on it raises a ``PyPowsyblError`` while
    the network data is read.

For instance, to let the active power of generators move freely in the load flow problem:

.. code-block:: python

    from pypowsybl.network import ElementType

    problem = opf.catalog.loadflow()
    problem.controls[opf.Target(ElementType.GENERATOR, opf.Quantity.ACTIVE_POWER)] = opf.Variable()

.. _opf-converter-setpoints:

Setpoints of voltage source converters
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

A voltage source converter has one setpoint on its DC side and one on its AC side, chosen by its IIDM mode. Each
setpoint has its own quantity:

.. list-table::
   :header-rows: 1

   * - Side
     - IIDM mode
     - Setpoint
     - Target
   * - DC
     - ``control_mode == 'P_PCC'``
     - ``target_p``
     - ``Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.ACTIVE_POWER)``
   * - DC
     - ``control_mode == 'V_DC'``
     - ``target_v_dc``
     - ``Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.DC_VOLTAGE)``
   * - AC
     - ``voltage_regulator_on``
     - ``target_v_ac``
     - ``Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.VOLTAGE)``
   * - AC
     - ``voltage_regulator_on`` false
     - ``target_q``
     - ``Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.REACTIVE_POWER)``

The treatment says how a setpoint is held; the IIDM mode of the converter says which one. A control applies only to
the converters whose mode uses its setpoint, and has no effect on the others: ``Fixed`` on ``ACTIVE_POWER`` holds the
converters in ``P_PCC`` mode and leaves those in ``V_DC`` mode free. Only converters connected on their AC side carry a
control.

The predefined problems hold the four setpoints with ``Fixed``.

Limits
~~~~~~

The bounds of the network variables are always enforced: bus voltages, active and reactive power of the units. ``problem.limits`` (:class:`Limits`) adds:

- ``enforced``: optional limits. Only ``Target(ElementType.LINE, Quantity.CURRENT)``, the permanent current limits of
  lines, can be added for now; any other target raises a ``ValueError``;
- ``reactive_bounds_reduction``: fraction by which the reactive power ranges of generators, batteries and VSC
  converter stations are narrowed (0.1 by default);
- ``default_voltage_bounds``: voltage bounds (min, max), in per unit, for buses whose voltage level has none.

For now limits of detailed DC equipment use fixed placeholders.

Network model
~~~~~~~~~~~~~

``problem.model`` describes the network equations. :class:`AcDcModel` is the only model for now. It solves the full AC and
DC equations. Its ``twt_split_shunt_admittance`` option splits the shunt admittance of transformers between both sides.

Custom cost function
~~~~~~~~~~~~~~~~~~~~

A cost function is a subclass of :class:`CostFunction` whose ``create`` method returns a pyoptinterface expression,
built from the network data cache and the optimization variables.

Like the rest of the problem, the cost function is deep copied when the run starts: it must support
``copy.deepcopy``.

Checks
~~~~~~

A :class:`checks.Check` pairs a title with a function ``(network, problem) -> None`` that raises a
:class:`checks.NetworkCheckError` when the network does not meet its condition. The run raises it again with the
check attached: its message starts with the title and its ``check`` attribute is the check that failed. Any other
exception raised by the function goes through unchanged. The checks of the predefined problems
are objects of the module ``opf.checks``, so that they can be removed or added back:

.. code-block:: python

    problem = opf.catalog.loadflow()
    problem.checks.remove(opf.checks.DC_COMPONENTS_GROUNDED)
    problem.checks.append(opf.checks.Check('Bus count', my_check))


Solver
------

The OPF uses `PyOptInterface <https://metab0t.github.io/PyOptInterface/>`_ with `IPOPT <https://github.com/coin-or/Ipopt>`_ as the default solver of the optimal power flow.

The IPOPT native library is not shipped with PyPowSyBl nor PyOptInterface. When it is not available, running an OPF raises ``RuntimeError: IPOPT library is not loaded``. To install a precompiled IPOPT and make it discoverable, follow the `PyOptInterface IPOPT setup guide <https://metab0t.github.io/PyOptInterface/getting_started.html#ipopt>`_.


Solve parameters
----------------

:class:`SolveParameters` sets how a problem is solved: ``engine``, the solver (:class:`SolverType`, IPOPT by default),
and ``engine_options``, passed to the solver as they are:

.. code-block:: python

    parameters = opf.SolveParameters(engine=opf.SolverType.KNITRO, engine_options={'feastol': 1e-3})
    result = opf.run(network, opf.catalog.redispatching(), parameters)


Settings
--------

:class:`Settings` sets how the framework acts:

- ``write_back``: when the solution is written back to the network. With ``WriteBack.ON_SUCCESS``, the default, it is
  written when the solve converges. With ``WriteBack.NEVER``, the network is left unchanged;
- ``verbosity``: how much the run writes. ``Verbosity.NORMAL``, the default, keeps the output of the solver and the
  logs as they are. ``Verbosity.SILENT`` removes most output of the solver;
- ``default_voltage_bounds``: voltage bounds (min, max), in per unit, for buses whose voltage level has none, unless
  the problem sets them. (0.8, 1.1) by default.

Settings are immutable. The settings passed to :func:`run` apply to that run only. Without them, the run uses the
global settings, read with :func:`get_settings` and set with :func:`set_settings`. Keywords change only the values
they name, starting from the current global settings; a :class:`Settings` instance replaces them all:

.. code-block:: python

    opf.set_settings(write_back=opf.WriteBack.NEVER)  # other values kept

    opf.set_settings(opf.Settings(write_back=opf.WriteBack.NEVER))  # other values back to their defaults

    opf.set_settings(opf.Settings())  # all values back to their defaults


Results
-------

:func:`run` returns an :class:`OpfResult`:

- ``converged``: ``True`` when the solver ends with an optimal or locally solved status;
- ``status``: the name of the solver termination status, for instance ``LOCALLY_SOLVED`` or ``LOCALLY_INFEASIBLE``;
- ``objective``: the value of the objective at the end of the solve;
- ``problem``, ``parameters``, ``settings``: the problem, parameters and settings used for the run.

When the solution is written back, the computed operating point and the power flow results are stored in the
network, and can be read from the usual network dataframes.


Migrating from run_ac
---------------------

``run_ac``, ``OptimalPowerFlow``, ``OptimalPowerFlowParameters`` and ``OptimalPowerFlowMode`` are deprecated. Each
legacy parameter has its place in the new API:

.. list-table::
   :header-rows: 1

   * - Legacy
     - New API
   * - ``mode=OptimalPowerFlowMode.LOADFLOW``, ``REDISPATCHING``, ``ACDC``
     - ``catalog.loadflow()``, ``catalog.redispatching()``, ``catalog.dc_loss_minimization()``
   * - ``reactive_bounds_reduction``, ``default_voltage_bounds``
     - ``problem.limits.reactive_bounds_reduction``, ``problem.limits.default_voltage_bounds``
   * - ``twt_split_shunt_admittance``
     - ``problem.model = AcDcModel(twt_split_shunt_admittance=True)``
   * - ``solver_type``, ``solver_options``
     - ``SolveParameters(engine=..., engine_options=...)``
   * - ``True`` or ``False`` returned
     - ``result.converged``

For instance:

.. code-block:: python

    # Before
    opf.run_ac(network, opf.OptimalPowerFlowParameters(mode=opf.OptimalPowerFlowMode.REDISPATCHING))

    # After
    result = opf.run(network, opf.catalog.redispatching())

Unlike ``run_ac``, :func:`run` uses the global settings when it is given none.
