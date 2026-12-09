Running a state estimation
==========================

.. currentmodule:: pypowsybl.stateestimation

.. testsetup:: *

    import pandas as pd
    import pypowsybl as pp
    import pypowsybl.loadflow as lf
    import pypowsybl.network as pn
    import pypowsybl.stateestimation as se

You can use the module :mod:`pypowsybl.stateestimation` to estimate the state of a network from measurements.
A state estimation computes the voltage magnitude and the voltage angle of every bus that the measurements determine.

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

You can get the list of the state estimation implementations, which are called providers, and the default one:

.. doctest::

    >>> se.get_provider_names()
    ['OpenLoadFlow']
    >>> se.get_default_provider()
    'OpenLoadFlow'

Measurements
------------

The state estimation reads the measurements from the ``measurements`` extension of the equipment of the network.
A measurement has an identifier, a type, a value, a standard deviation and a validity flag. A measurement on a branch
also has a side. Give each measurement an identifier that is unique in the network, because the measurement results
are indexed by it. The dataframes of this module identify a piece of equipment by ``element_id``.

The estimation uses these types of measurement:

- ``VOLTAGE``: the voltage magnitude at the terminal, in kV
- ``ACTIVE_POWER`` and ``REACTIVE_POWER``: the power that flows into the equipment at the terminal, in MW and MVar
- ``CURRENT``: the current magnitude at one side of a branch, in A

The estimation does not use a measurement:

- that is not valid
- that has no standard deviation, or a standard deviation that is not positive
- whose value is not a finite number
- that is on a branch and has no side

In this example the measurements are created from the result of a load flow. Each line gets a measurement of the
active power, of the reactive power and of the voltage at its side one:

.. doctest::

    >>> network = pn.create_ieee14()
    >>> results = lf.run_ac(network)
    >>> lines = network.get_lines()
    >>> buses = network.get_buses()
    >>> measurements = pd.concat([
    ...     pd.DataFrame({'id': lines.index + '_P1', 'type': 'ACTIVE_POWER', 'value': lines.p1, 'standard_deviation': 1.0}),
    ...     pd.DataFrame({'id': lines.index + '_Q1', 'type': 'REACTIVE_POWER', 'value': lines.q1, 'standard_deviation': 1.0}),
    ...     pd.DataFrame({'id': lines.index + '_V1', 'type': 'VOLTAGE', 'value': lines.bus1_id.map(buses.v_mag), 'standard_deviation': 0.1})])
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
    >>> observability.islands.head(3)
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

    >>> observability.elements.head(3)
                observable
    element_id            
    L1-2-1            True
    L1-5-1            True
    L2-3-1            True
    >>> observability.redundancies.head(3)
                                   redundancy
    element_id quantity       side           
    L1-2-1     ACTIVE_POWER   ONE   REDUNDANT
               REACTIVE_POWER ONE   REDUNDANT
    L1-5-1     ACTIVE_POWER   ONE   REDUNDANT

Estimation
----------

The function :func:`estimate` runs the state estimation. With the parameter ``write_results_to_network``, the
estimated state is written to the network. The dataframe ``component_results`` has one row per synchronous component
that the estimation covers. The rest of this page calls it a component:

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

The estimated voltages and flows are then read from the network, like the results of a load flow:

.. doctest::
    :options: +NORMALIZE_WHITESPACE

    >>> network.get_buses()[['v_mag', 'v_angle']].head(3).round(3)
             v_mag  v_angle
    id                     
    VL1_0  143.100    0.000
    VL2_0  141.075   -4.983
    VL3_0  136.350  -12.725

The result object holds the results that the network cannot hold. For each measurement that the estimation used, it
gives the estimated value of the measured quantity and the residual. The residual is the measured value minus the
estimated value. Measurements that were merged or summed all have the same values, see the
:doc:`API reference </reference/stateestimation>`:

.. doctest::
    :options: +NORMALIZE_WHITESPACE

    >>> result.measurement_results[['measured_value', 'estimated_value', 'residual']].head(3).round(3)
                    measured_value  estimated_value  residual
    measurement_id                                           
    L10-11-1_P1             -3.785           -3.785       0.0
    L10-11-1_Q1             -1.615           -1.615       0.0
    L10-11-1_V1             12.612           12.612       0.0

The residuals are zero in this example, because the measured values are the exact values of the load flow.
The column ``normalized_residual`` is the residual divided by the standard deviation of the residual. This is not the
standard deviation of the measurement. The column ``residual_above_threshold`` is true when the absolute value of the
normalized residual is above the parameter ``residual_threshold``.

When the measurements do not make a component fully observable, the parameter ``unobservable_policy`` decides
the outcome:

- ``ESTIMATE_OBSERVABLE_ISLANDS``, the default: each observable island is estimated separately, with a reference bus
  of its own. When the component has several observable islands, the column ``reference_bus_ids`` lists one bus per
  island.
- ``SKIP_COMPONENT``: the component is not estimated, and its status is ``UNOBSERVABLE``.
- ``THROW``: the estimation fails with an error.

The voltage angle of a reference bus is fixed, and the angles of the other buses of its island are relative to it.
The angles of two islands cannot be compared.

With ``ESTIMATE_OBSERVABLE_ISLANDS``, the status of such a component is ``ESTIMATED``, and the status of the
estimation is ``FULLY_ESTIMATED``. The buses outside the observable islands have no estimated voltage. The column
``status_text`` gives the number of observable buses.

Reports
-------

A report lists the steps of the computation. To get it, pass a ``report_node`` argument to :func:`estimate`
or to :func:`analyse_observability`:

.. code-block:: python

    >>> report_node = pp.report.ReportNode('State estimation report')
    >>> result = se.estimate(network, report_node=report_node)
    >>> print(report_node)
    + State estimation report
       + State estimation on network 'ieee14cdf'
          + Network CC0 SC0
             + Network info
                Network has 14 buses and 20 branches
                Network balance: active generation=272.4 MW, active load=258.99999999999994 MW, reactive generation=0.0 MVar, reactive load=73.5 MVar
                Angle reference bus: VL1_0
                Slack bus: VL1_0
             + 46 measurement(s) built from 51 IIDM measurement(s)
                7 measurement(s) merged as duplicates
                2 zero injection pseudo-measurement(s) added
             14 of 14 bus(es) observable, in 1 observable island(s). 0 branch(es) unobservable
             Voltage initialization with method Uniform Values
             State estimation completed successfully (status=ESTIMATED, iterationCount=4)

Parameters
----------

The default parameters are:

.. doctest::

    >>> se.Parameters()
    Parameters(voltage_init_mode=UNIFORM_VALUES, zero_injection_mode=HIGH_CONFIDENCE_MEASUREMENT, bus_injection_policy=REQUIRE_ALL_METERED, duplicate_measurement_policy=MERGE_INVERSE_VARIANCE, unobservable_policy=ESTIMATE_OBSERVABLE_ISLANDS, component_mode=MAIN_CONNECTED, relative_standard_deviation_floor=0.0, residual_threshold=3.0, write_results_to_network=False, provider_parameters={})

For more details on each parameter, please refer to the :doc:`API reference </reference/stateestimation>`.

Some parameters are specific to a provider. You can list their names, and set them as a dictionary of strings:

.. doctest::

    >>> se.get_provider_parameters_names()
    ['maxIterations', 'tolerance', 'maxStep', 'excludeCurrentsOnFirstIteration', 'minRealisticVoltage', 'maxRealisticVoltage']
    >>> parameters = se.Parameters(provider_parameters={'maxIterations': '10'})
