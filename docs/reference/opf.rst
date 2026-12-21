=====================
Optimal power flow
=====================

.. module:: pypowsybl.opf

The opf module runs AC/DC optimal power flows. It is a beta feature: its API and behavior may change in future
versions. See the user guide for an introduction.

Running an optimal power flow
-----------------------------

.. autosummary::
   :toctree: api/
   :nosignatures:

    run

Predefined problems
-------------------

The ``catalog`` module builds predefined problems. Each call returns a new problem.

.. currentmodule:: pypowsybl.opf.catalog

.. autosummary::
   :toctree: api/
   :nosignatures:

    loadflow
    redispatching
    dc_loss_minimization

.. currentmodule:: pypowsybl.opf

Describing a problem
--------------------

.. autosummary::
   :toctree: api/
   :nosignatures:
   :template: autosummary/class.rst

    OpfProblem
    Limits
    NetworkModel
    AcDcModel
    Penalized
    Variable
    Fixed
    Target
    CostFunction

.. autosummary::
   :toctree: api/
   :nosignatures:

    CostFunction.create

Controls and limits are keyed by a target, whose quantity is one of:

.. autosummary::
   :toctree: api/
   :template: autosummary/class_without_members.rst

    Quantity

Checks of the network
---------------------

The ``checks`` module holds the checks of the network run before the solve. The function of a check raises a
``NetworkCheckError`` when the network fails it. The checks of the predefined problems
are ``DC_LINES_CONNECTED``, ``CONVERTERS_CONNECTED_ON_AC_SIDE``, ``ONE_DC_NOMINAL_VOLTAGE``,
``DC_COMPONENTS_GROUNDED`` and ``V_DC_CONVERTER_PER_DC_COMPONENT``, gathered in that order in the tuple ``DEFAULT_CHECKS``.

.. currentmodule:: pypowsybl.opf.checks

.. autosummary::
   :toctree: api/
   :nosignatures:
   :template: autosummary/class.rst

    Check
    NetworkCheckError

.. autosummary::
   :toctree: api/
   :nosignatures:

    default_checks

.. currentmodule:: pypowsybl.opf

Solve parameters
----------------

.. autosummary::
   :toctree: api/
   :nosignatures:
   :template: autosummary/class.rst

    SolveParameters

.. autosummary::
   :toctree: api/
   :template: autosummary/class_without_members.rst

    SolverType

Settings
--------

.. autosummary::
   :toctree: api/
   :nosignatures:
   :template: autosummary/class.rst

    Settings

.. autosummary::
   :toctree: api/
   :template: autosummary/class_without_members.rst

    WriteBack
    Verbosity

Global settings, used by :func:`run` when no settings are passed:

.. autosummary::
   :toctree: api/
   :nosignatures:

    get_settings
    set_settings

Results
-------

.. autosummary::
   :toctree: api/
   :nosignatures:
   :template: autosummary/class.rst

    OpfResult
