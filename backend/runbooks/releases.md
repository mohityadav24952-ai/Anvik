# Problems after a release

## Errors that start at a release
Read the code difference between the two releases and match it with the error text and line. Rolling back is the safest first fix. A small patch is an option when rollback is not possible.

## Wrong results without errors
Failing synthetic checks with a normal error rate mean the system answers with wrong values. Compare the expected and actual value, work out the ratio, and look for a changed formula, comparison or rate setting.

## Changed response fields
A KeyError or TypeError in a caller straight after another service was released often means the response contract changed: a field was renamed or its type changed. The cause is the service that changed its response, not the caller that fails.
