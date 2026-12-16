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
    acdc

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
    Target
    CostFunction

.. autosummary::
   :toctree: api/
   :nosignatures:

    CostFunction.create
    CostFunction.priced

Controls and limits are keyed by a target, whose quantity is one of:

.. autosummary::
   :toctree: api/
   :template: autosummary/class_without_members.rst

    Quantity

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

.. data:: settings

   Global :class:`Settings`, used by :func:`run` when no settings are passed. Change its attributes to change them,
   for instance ``pypowsybl.opf.settings.write_back = WriteBack.NEVER``.

Results
-------

.. autosummary::
   :toctree: api/
   :nosignatures:
   :template: autosummary/class.rst

    OpfResult
