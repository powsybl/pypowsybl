Running a state estimation
==========================

.. warning::

    The state estimation is currently a beta feature. Its API and behavior may change in future versions.

.. currentmodule:: pypowsybl.stateestimation

.. testsetup:: *

    import pandas as pd
    import pypowsybl as pp
    import pypowsybl.loadflow as lf
    import pypowsybl.network as pn
    import pypowsybl.stateestimation as se

You can use the module :mod:`pypowsybl.stateestimation` to estimate the state of a network from measurements.
A state estimation computes the voltage magnitude and the voltage angle of the buses of the network.
A bus is observable when the measurements determine its voltage. Only observable buses are estimated.

Start by importing the module:

.. code-block:: python

   import pandas as pd
   import pypowsybl as pp
   import pypowsybl.loadflow as lf
   import pypowsybl.network as pn
   import pypowsybl.stateestimation as se

For detailed documentation of the classes and methods, please refer to the
:mod:`API reference <pypowsybl.stateestimation>`.

Providers
---------

A state estimation implementation is called a provider. You can list the providers and get the default one:

.. doctest::

    >>> se.get_provider_names()
    ['OpenStateEstimation']
    >>> se.get_default_provider()
    'OpenStateEstimation'

Measurements
------------

The state estimation reads the measurements from the ``measurements`` extension of the equipment of the network.
The dataframe of this extension is indexed by ``element_id``, the identifier of the equipment. Its columns are:

- ``id``: the identifier of the measurement. Give each measurement an identifier that is unique in the network,
  because the measurement results are indexed by it.
- ``type``: the type of the measurement
- ``side``: ``ONE``, ``TWO`` or ``THREE``, for a measurement on equipment with several terminals
- ``value``: the measured value
- ``standard_deviation``: the standard deviation of the measurement, in the unit of the value
- ``valid``: whether the measurement is valid

The ``OpenStateEstimation`` provider uses these types of measurement:

- ``VOLTAGE``: the voltage magnitude of the bus that the equipment is connected to, in kV
- ``ACTIVE_POWER`` and ``REACTIVE_POWER``: the power that flows from the bus into the equipment, in MW and MVar.
  The active power of a generator that produces power is negative.
- ``CURRENT``: the current magnitude at one side of a branch, in A

It does not use a measurement:

- of another type
- that is not valid
- whose value is not a finite number
- whose standard deviation is missing, or is not a positive number
- that has no side, on equipment with several terminals
- of the power of a shunt compensator
- of the power of a generator, a load or other equipment with one terminal, when other equipment of this kind
  at the same bus has no power measurement. The parameter ``bus_injection_policy`` changes this rule.
- on equipment that is outside the estimated synchronous components

In this example the measured values are the results of a load flow. Each line gets a measurement of the
active power, of the reactive power and of the voltage at side one:

.. doctest::

    >>> network = pn.create_ieee14()
    >>> results = lf.run_ac(network)
    >>> lines = network.get_lines()
    >>> buses = network.get_buses()
    >>> voltages = lines.bus1_id.map(buses.v_mag)
    >>> measurements = pd.concat([
    ...     pd.DataFrame({'id': lines.index + '_P1', 'type': 'ACTIVE_POWER', 'value': lines.p1, 'standard_deviation': 1.0}),
    ...     pd.DataFrame({'id': lines.index + '_Q1', 'type': 'REACTIVE_POWER', 'value': lines.q1, 'standard_deviation': 1.0}),
    ...     pd.DataFrame({'id': lines.index + '_V1', 'type': 'VOLTAGE', 'value': voltages, 'standard_deviation': 0.1})])
    >>> measurements['side'] = 'ONE'
    >>> measurements['valid'] = True
    >>> measurements.index.name = 'element_id'
    >>> network.create_extensions('measurements', measurements)
    >>> len(network.get_extensions('measurements'))
    51

.. note::

    Create all the measurements of a piece of equipment in one call of ``create_extensions``. A second call
    replaces the measurements that the equipment already has.

    A measurement on a generator, a load or other equipment with one terminal has no side. Create these
    measurements from a separate dataframe that has no column ``side``.

Observability analysis
----------------------

An observability analysis finds the parts of the network whose state the measurements determine. It does not use
the measured values and does not run an estimation. The result assigns each bus to an island. An island is observable
or not observable. The buses of an observable island can be estimated together.

.. doctest::
    :options: +NORMALIZE_WHITESPACE

    >>> observability = se.analyse_observability(network)
    >>> observability.status
    <ObservabilityStatus.COMPLETED: 'COMPLETED'>
    >>> observability.islands.sort_index().head(3)
            island_num      status
    bus_id                        
    VL10_0           1  OBSERVABLE
    VL11_0           1  OBSERVABLE
    VL12_0           1  OBSERVABLE
    >>> observability.islands.status.value_counts()
    status
    OBSERVABLE    14
    Name: count, dtype: int64

Here the 14 buses are in one observable island, so the whole network can be estimated.

The result also gives the observability of each piece of equipment, and the redundancy of each measured quantity.
A quantity is ``CRITICAL`` when its observable island is no longer observable without the measurement of this quantity:

.. doctest::
    :options: +NORMALIZE_WHITESPACE

    >>> observability.elements.loc[['L1-2-1', 'L1-5-1', 'L2-3-1']]
                observable
    element_id            
    L1-2-1            True
    L1-5-1            True
    L2-3-1            True
    >>> redundancies = observability.redundancies
    >>> redundancies[redundancies.redundancy == 'CRITICAL']
                                 redundancy
    element_id quantity     side           
    L7-8-1     ACTIVE_POWER ONE    CRITICAL
    L7-9-1     ACTIVE_POWER ONE    CRITICAL

With the ``OpenStateEstimation`` provider, the redundancy of a voltage measurement is in the rows of the generators,
the loads and the shunt compensators of the measured bus. These rows have an empty side.

Estimation
----------

The function :func:`estimate` runs the state estimation. The dataframe ``component_results`` has one row per
synchronous component that the parameter ``component_mode`` selects. The rest of this page calls a synchronous
component a component:

.. doctest::
    :options: +NORMALIZE_WHITESPACE

    >>> parameters = se.Parameters(write_results_to_network=True)
    >>> result = se.estimate(network, parameters)
    >>> result.status
    <StateEstimationStatus.FULLY_ESTIMATED: 'FULLY_ESTIMATED'>
    >>> result.component_results[['status', 'iteration_count', 'reference_bus_ids']]
            status  iteration_count reference_bus_ids
    num                                              
    0    ESTIMATED                4             VL1_0

The dataframe ``bus_results`` has one row per estimated bus. It gives the estimated voltage, and the power that the
equipment connected to the bus consumes:

.. doctest::
    :options: +NORMALIZE_WHITESPACE

    >>> result.bus_results[['v_mag', 'v_angle', 'p', 'q']].sort_index().head(3).round(3)
             v_mag  v_angle    p    q
    bus_id
    VL10_0  12.612  -15.097  9.0  5.8
    VL11_0  12.683  -14.791  3.5  1.8
    VL12_0  12.662  -15.076  6.1  1.6

With the parameter ``write_results_to_network``, the estimated voltages and flows are also written to the network.
The flows are then read from the network, like the results of a load flow:

.. doctest::
    :options: +NORMALIZE_WHITESPACE

    >>> network.get_lines()[['p1', 'q1', 'p2', 'q2']].sort_index().head(3).round(3)
                   p1      q1       p2      q2
    id
    L1-2-1    156.883 -20.404 -152.585  27.676
    L1-5-1     75.510   3.855  -72.748   2.229
    L10-11-1   -3.785  -1.615    3.798   1.645

The write first removes the voltages and the flows that are stored in the network. After the write, the voltage of
a bus and the flows of a branch are ``NaN`` where the estimation gives no value. This is also the case when the
estimation fails.

The dataframe ``measurement_results`` has one row for each measurement that the estimation used:

.. doctest::
    :options: +NORMALIZE_WHITESPACE

    >>> measurement_ids = ['L10-11-1_P1', 'L10-11-1_Q1', 'L10-11-1_V1']
    >>> result.measurement_results.loc[measurement_ids, ['measured_value', 'estimated_value', 'residual']].round(3)
                    measured_value  estimated_value  residual
    measurement_id                                           
    L10-11-1_P1             -3.785           -3.785       0.0
    L10-11-1_Q1             -1.615           -1.615       0.0
    L10-11-1_V1             12.612           12.612       0.0

The residuals are zero in this example, because the measured values are the exact values of the load flow.
A measurement with a large error has a large normalized residual. The column ``residual_above_threshold`` is true
when the absolute value of the normalized residual is above the parameter ``residual_threshold``.
The :class:`API reference <StateEstimationResult>` describes each column.

The ``OpenStateEstimation`` provider merges the measurements of the same quantity at the same place. In this example,
the voltage of a bus is measured on each line that starts at the bus. The provider also sums the power measurements
of the equipment that injects power at a bus, such as generators and loads. The rows of merged or summed measurements
all contain the values of the merged or summed measurement.

A component that is not fully observable
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

A component is fully observable when all its buses are in one observable island. For a component that is not
fully observable, the parameter ``unobservable_policy`` selects the result:

- ``ESTIMATE_OBSERVABLE_ISLANDS``, the default: each observable island of the component is estimated separately.
- ``SKIP_COMPONENT``: the component is not estimated, and its status is ``UNOBSERVABLE``.
- ``THROW``: the estimation raises an error.

Each estimated island has a reference bus of its own. The voltage angle of a reference bus is fixed, and the
angles of the other buses of its island are relative to it. The angles of two islands cannot be compared.
The column ``reference_bus_ids`` lists the reference buses of the estimated islands.

With ``ESTIMATE_OBSERVABLE_ISLANDS``, the ``OpenStateEstimation`` provider gives these results:

- The status of the component is the status of its observable island with the most buses. The status is
  ``UNOBSERVABLE`` when the component has no observable island.
- The buses outside the estimated islands have no row in ``bus_results``. The status of the estimation can be
  ``FULLY_ESTIMATED`` although some buses are not estimated.
- The column ``status_text`` gives the number of observable buses, of observable islands and of unobservable
  branches.

Reports
-------

A report lists the steps of the computation. To get it, pass a ``report_node`` argument to :func:`estimate`
or to :func:`analyse_observability`. In this example, ``...`` replaces lines and digits of the report:

.. doctest::
    :options: +ELLIPSIS, +NORMALIZE_WHITESPACE

    >>> report_node = pp.report.ReportNode('State estimation report')
    >>> result = se.estimate(network, report_node=report_node)
    >>> print(report_node)
    + State estimation report
       + State estimation on network 'ieee14cdf'
          + Network CC0 SC0
             + Network info
                ...
             + 46 measurement(s) built from 51 IIDM measurement(s)
                7 measurement(s) merged as duplicates
                2 zero injection pseudo-measurement(s) added
             14 of 14 bus(es) observable, in 1 observable island(s). 0 branch(es) unobservable
             Voltage initialization with method Uniform Values
             Iteration 1: objective function value=84411.19..., largest state change=0.3035... (BUS_PHI of bus VL14_0)
             ...
             State estimation completed successfully (status=ESTIMATED, iterationCount=4, objectiveFunctionValue=...)
    <BLANKLINE>

Parameters
----------

The default parameters are:

.. doctest::

    >>> se.Parameters()
    Parameters(voltage_init_mode=UNIFORM_VALUES, zero_injection_mode=HIGH_CONFIDENCE_MEASUREMENT, bus_injection_policy=REQUIRE_ALL_METERED, duplicate_measurement_policy=MERGE_INVERSE_VARIANCE, unobservable_policy=ESTIMATE_OBSERVABLE_ISLANDS, component_mode=MAIN_CONNECTED, relative_standard_deviation_floor=0.0, residual_threshold=3.0, write_results_to_network=False, provider_parameters={})

For more details on each parameter, please refer to the API reference of :class:`Parameters`.

Some parameters are specific to a provider. You can list their names, and set them as a dictionary of strings:

.. doctest::

    >>> se.get_provider_parameters_names()
    ['maxIterations', 'tolerance', 'maxStep', 'excludeCurrentsOnFirstIteration', 'minRealisticVoltage', 'maxRealisticVoltage']
    >>> parameters = se.Parameters(provider_parameters={'maxIterations': '10'})

Limitations
-----------

The ``OpenStateEstimation`` provider has these limitations:

- It does not support the zero injection mode ``EQUALITY_CONSTRAINT``. It raises an error for this mode.
- The dataframe ``quantity_accuracies`` contains the voltage magnitude of each estimated bus only.
- An island never has the status ``BORDER``.
