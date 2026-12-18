***********
Development
***********

In order to contribute to this package, one needs a development system.

Development setup
=================

See the *Step by step installation (virtual environment)* section in the readme. Mind the remarks for dev mode.

* Clone the GitHub repository into the D:\fluidsolve folder. The folder must be empty (or not exist yet).
* Create and activate a virtual environment.
* Install fluidsolve in editable mode, including the dev, test and doc extras.
    In the terminal:

        .. code-block:: console

            git clone https://github.com/DOSprojects/fluidsolve.git D:\fluidsolve
            D:
            cd \fluidsolve
            python -m venv .venv
            .venv\Scripts\activate
            pip install -e ".[dev,test,doc]"

    This will give an error if git is not initialized. The documentation build needs git to get the version.
* Run the tests:

    .. code-block:: console

        python -m pytest

Coding guidelines
=================

* Use Python 3
* Use docstrings for classes, methods and functions
* Use Google style docstrings (``Args:``, ``Returns:``, ``Raises:``); they are rendered by Sphinx napoleon
* Document constructor arguments in the class docstring (``__init__`` itself needs none)
* Property setters do not need a docstring; document the getter

Conventions
-----------

* Classes are ``PascalCased``
* Attributes are ``camelCased``
* Methods are ``camelCased``
* Functions are ``camelCased``
* Local variables are ``lowercased``
* Use 2 spaces indentation
* Triple single quotes `'''` for docstrings
* Single quotes `'` for string literals

Testing
-------

Little testing has been written.
However, tests are strongly encouraged for anything with non-trivial logic.

Gotchas
-------

* To Do.

Submitting a Change Request
===========================

* Change Requests are always welcome.
* Please add an entry to `CHANGELOG.rst <../../CHANGELOG.rst>`_ in your CR.
* It helps a lot if the CR description provides some context on what you are trying to do and why you think it's a good idea.
* The smaller the CR, the more quickly it might be reviewed.
* Keep in mind this is a hobby project and there can be months with little or no time to spend on this.
* Help with coding is a more valuable option; this whole module is not rocket science.

Filing a bug
============

* Please describe what you saw, what you expected to see, and how the bug can be reproduced.
* If it comes with a test case, even better!
