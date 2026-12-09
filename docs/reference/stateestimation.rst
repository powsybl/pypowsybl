State estimation
================

.. module:: pypowsybl.stateestimation


Run a state estimation
----------------------

You can run a state estimation and an observability analysis using the following methods:

.. autosummary::
   :nosignatures:
   :toctree: api/

    estimate
    analyse_observability
    set_default_provider
    get_default_provider
    get_provider_names
    get_provider_parameters_names


Parameters
----------

The execution of the state estimation can be customized using state estimation parameters.

.. autosummary::
   :nosignatures:
   :toctree: api/

    Parameters
    VoltageInitMode
    ZeroInjectionMode
    BusInjectionPolicy
    DuplicateMeasurementPolicy
    UnobservablePolicy
    ComponentMode


Results
-------

When the state estimation is completed, you can inspect its results:

.. autosummary::
   :nosignatures:
   :toctree: api/

    StateEstimationResult
    StateEstimationResult.status
    StateEstimationResult.component_results
    StateEstimationResult.measurement_results
    StateEstimationResult.quantity_accuracies
    StateEstimationStatus

The result of an observability analysis has its own class:

.. autosummary::
   :nosignatures:
   :toctree: api/

    ObservabilityResult
    ObservabilityResult.status
    ObservabilityResult.status_text
    ObservabilityResult.islands
    ObservabilityResult.elements
    ObservabilityResult.redundancies
    ObservabilityStatus
