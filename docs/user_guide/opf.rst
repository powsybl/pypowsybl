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

:func:`run` takes the network, the problem to solve, and optionally the solve parameters and the settings:

.. code-block:: python

    result = opf.run(network, problem, parameters, settings)

It works on copies of the problem and the parameters, taken when it starts: changing them afterwards does not affect
the run nor its result. Settings are immutable.


Predefined problems
-------------------

The module ``opf.catalog`` builds predefined problems. Each call returns a new :class:`OpfProblem`, which can be changed
before running it.

.. list-table::
   :header-rows: 1

   * - Problem
     - What it solves
   * - ``catalog.loadflow()``
     - Keeps every control of the units (generators, batteries and VSC converter stations) as close as possible to its
       setpoint, with a quadratic penalty on the deviation.
   * - ``catalog.redispatching()``
     - Enforces the permanent current limits of lines, at the lowest deviation of the active power and voltage of
       generators and VSC converter stations from their setpoints. The controls of batteries are free.
   * - ``catalog.dc_loss_minimization()``
     - Minimizes the losses of the DC system (see the AC/DC model overview below). The other controls are free.

All three problems hold the setpoints of voltage source converters (see :ref:`opf-converter-setpoints`).


Describing a problem
--------------------

An :class:`OpfProblem` has five parts:

- ``cost_function``: what is minimized besides the control penalties, or ``None``;
- ``controls``: for each control, how it is treated;
- ``limits``: which limits are enforced, and fallbacks for limits the network does not give;
- ``model``: which network equations are solved;
- ``checks``: checks of the network run before the solve, in the order of the dictionary. Empty by default; the
  predefined problems carry the checks provided (DC and non-empty network). One key is one title, so a check can be
  removed or added.

Controls
~~~~~~~~

Controls are rules per element family, keyed by a :class:`Target`: an element family and a :class:`Quantity`.
The quantities that are controls are:

- generators, batteries and VSC converter stations: ``ACTIVE_POWER`` and ``VOLTAGE``;
- voltage source converters: ``ACTIVE_POWER``, ``DC_VOLTAGE``, ``VOLTAGE`` and ``REACTIVE_POWER``, one per setpoint
  (see below).

Each control is given one of these treatments:

- :class:`Penalized`: the control stays near its setpoint. The deviation ``delta`` from the setpoint adds
  ``linear * delta + quadratic * delta**2`` to the objective. The linear term is signed;
- :class:`Variable`: the control is free within its limits, without penalty;
- :class:`Fixed`: the control is held at its setpoint by an equality. Accepted on voltage source converters only; on
  another family, it raises a ``ValueError``.

A control missing from the problem is free, as with :class:`Variable`.

For generators, batteries and VSC converter stations, the elements that carry a control are:

- active power: connected generators and batteries, rectifier VSC converter stations;
- voltage: elements with ``voltage_regulator_on``, on the bus they are connected to.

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

The predefined problems hold the four setpoints with ``Fixed``. A problem built without the catalog leaves them free
unless it declares them. For instance, to keep the DC voltage of the ``V_DC`` converters and leave the active power
of the others free:

.. code-block:: python

    problem = opf.catalog.loadflow()
    problem.controls[opf.Target(ElementType.VOLTAGE_SOURCE_CONVERTER, opf.Quantity.ACTIVE_POWER)] = opf.Variable()

Limits
~~~~~~

The bounds of the network variables are always enforced: bus voltages, active and reactive power of the units, and the
placeholder DC limits listed at the end of this page. ``problem.limits`` (:class:`Limits`) adds:

- ``enforced``: optional limits. Only ``Target(ElementType.LINE, Quantity.CURRENT)``, the permanent current limits of
  lines, can be added for now; any other target raises a ``ValueError``;
- ``reactive_bounds_reduction``: fraction by which the reactive power ranges of generators, batteries and VSC
  converter stations are narrowed (0.1 by default);
- ``default_voltage_bounds``: voltage bounds (min, max), in per unit, for buses whose voltage level has none. When
  ``None``, the value of the settings is used.

Network model
~~~~~~~~~~~~~

``problem.model`` describes the network equations. :class:`AcDcModel`, the only model for now, solves the full AC and
DC equations. Its ``twt_split_shunt_admittance`` option splits the shunt admittance of transformers between both sides.

Custom cost function
~~~~~~~~~~~~~~~~~~~~

A cost function is a subclass of :class:`CostFunction` whose ``create`` method returns a pyoptinterface expression,
built from the network data cache and the optimization variables. These two classes are internal: their interface may
change. The following cost function minimizes the total generation. The active power variables of generators follow
the load sign convention, so the generated power is their opposite:

.. code-block:: python

    import pyoptinterface as poi

    class MinimizeTotalGeneration(opf.CostFunction):
        def create(self, network_cache, variable_context):
            cost = poi.ExprBuilder()
            for gen_num, row in enumerate(network_cache.generators.itertuples(index=False)):
                if row.bus_id:
                    cost -= variable_context.gen_p_vars[gen_num]
            return cost

    problem = opf.catalog.loadflow()
    problem.cost_function = MinimizeTotalGeneration()
    problem.controls[opf.Target(ElementType.GENERATOR, opf.Quantity.ACTIVE_POWER)] = opf.Variable()
    result = opf.run(network, problem)

Like the rest of the problem, the cost function is deep copied when the run starts: it must support
``copy.deepcopy``, and the run uses the copy, found on ``result.problem.cost_function``. Read what the cost function
needs from large objects, such as a network, when building it, rather than keeping a reference to them, which would
be copied at each run.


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

An option the solver does not know is handled differently by each solver:

- Knitro: :func:`run` raises a ``ValueError`` naming the option, before building the model;
- Ipopt: the option is ignored, and Ipopt prints a message about it when it solves. The run goes on without it.

Under Ipopt, a value of a type PyOptInterface does not accept (only ``int``, ``float`` and ``str`` are accepted, so
not ``bool``, ``numpy.float64`` or ``None``) raises a ``ValueError`` ("Unsupported parameter type").


Settings
--------

:class:`Settings` sets how the framework acts:

- ``write_back``: when the solution is written back to the network. With ``WriteBack.ON_SUCCESS``, the default, it is
  written when the solve converges. With ``WriteBack.NEVER``, the network is left unchanged;
- ``verbosity``: how much the run writes. ``Verbosity.NORMAL``, the default, keeps the output of the solver and the
  logs as they are. ``Verbosity.SILENT`` removes the output of the solver, except the message Ipopt prints for an option it does not
  know. The warnings of the components of the
  framework then drop to the DEBUG level and their errors remain; its INFO logs are still emitted;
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


AC/DC model overview
--------------------

In AC/DC mode, OPF solves AC and DC equations in the same optimization problem. The model includes:

- AC bus voltage magnitudes and angles;
- AC generated active and reactive powers;
- DC node voltages;
- DC line currents;
- VSC active and reactive powers;
- Converter DC currents.

AC/DC objective function
~~~~~~~~~~~~~~~~~~~~~~~~

In AC/DC mode, the current objective function minimizes the resistive losses of the DC lines
and the losses of the converters:

.. math::

    \min \sum_l R_l I_l^2 + \sum_c P_{loss,c}

where ``I`` is the current variable of each modeled DC line, ``R`` its resistance, and
:math:`P_{loss,c}` the converter loss defined below.


DC buses
~~~~~~~~

DC nodes satisfy a current-balance equation:

.. math::

    \sum_i I_i = 0

where the currents are defined as flowing out of the DC node.


DC lines
~~~~~~~~

A DC line between ``dc_node1`` and ``dc_node2`` is modeled with Ohm's law.

For a line resistance ``R`` and node voltages ``V1`` and ``V2``:

.. math::

    I = \frac{V_1 - V_2}{R}

``I`` is oriented from ``dc_node1`` to ``dc_node2``: it is positive when current flows out of
``dc_node1`` towards the line.


DC switches
~~~~~~~~~~~

A closed DC switch between ``dc_node1`` and ``dc_node2`` is modeled with a resistance ``r``:

.. math::

    V_1 - V_2 - r \cdot I = 0

with ``I`` oriented from ``dc_node1`` to ``dc_node2``. The equation is written in this form
rather than as :math:`I = (V_1 - V_2) / r` because ``r = 0`` is a normal value for a switch.


Voltage source converters
~~~~~~~~~~~~~~~~~~~~~~~~~

A voltage source converter links one AC bus to two DC nodes.

A VSC has either the active power on the AC side as its DC-side setpoint (``P_PCC`` mode), or the voltage difference
between its two DC nodes (``V_DC`` mode). The model does not impose these setpoints: they are held only when the
corresponding control of the problem is ``Fixed`` (see :ref:`opf-converter-setpoints`), as are the AC voltage and the
reactive power of the converter. When the ``DC_VOLTAGE`` control is ``Fixed``, the voltage target of a ``V_DC``
converter is:

.. math::

    V^{target}_{DC} = V_1 - V_2

Converter power balance
~~~~~~~~~~~~~~~~~~~~~~~

The converter DC current ``I`` is oriented from ``dc_node1`` to ``dc_node2``.

The DC-side converter power is:

.. math::

    P_{DC} = I \cdot (V_1 - V_2)

The AC-side converter active power ``P_AC`` follows the converter AC-terminal load convention. ``P_AC > 0`` means the converter absorbs active power from the AC network, and ``P_AC < 0`` means it injects active power into the AC network. For ``P_PCC`` mode, ``target_p`` and the written ``p_ac`` value follow this convention.


The active-power balance of the converter is:

.. math::

    P_{AC} + P_{DC} = P_{loss}

with:

.. math::

    P_{loss} \geq 0


Converter losses are modeled as a function of the DC current magnitude:

.. math::

    P_{loss} = a + b \cdot |I| + c \cdot |I|^2

where:

- \(I\) is the DC current oriented from ``dc_node1`` to ``dc_node2``;
- \(a\) is the idle loss;
- \(b\) is the switching loss coefficient;
- \(c\) is the resistive loss coefficient.


In rectifier mode, power flows from AC to DC:

.. math::

    P_{AC} \gt 0,\quad P_{DC} \lt 0

In inverter mode, power flows from DC to AC:

.. math::

    P_{AC} \lt 0,\quad P_{DC} \gt 0


DC voltage bases
----------------

In AC/DC OPF, networks with several nominal voltages inside the same DC component are rejected before solving.


Scope and limitations
---------------------

As a beta, the optimal power flow in the AC/DC mode applies fixed placeholder for these operating limits instead of reading them from the network:

- VSC reactive power bounds;
- DC node voltage bounds;
- DC line current bounds.
