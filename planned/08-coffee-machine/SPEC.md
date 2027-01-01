# Coffee Machine

Contains spoilers. Status: **built**, see [challenges/08-coffee-machine](../../challenges/08-coffee-machine/).

- **Level:** medium
- **Technology:** Apache Tomcat
- **Type:** Lab (see [shared design](../README.md#shared-design-of-the-labs))
- **challenge.conf:** `FLAGS=(FLAG)`, `SECRETS=(SEED TERMINAL_PASSWORD)`

## Story

The ordering system of a coffee roaster runs on Tomcat. The only person who knew it has left.

## Learning goal

Understand the layout of a Tomcat server: connectors, contexts, deployments, users and the different log files.

## Setup

`report` and `shell`. Evidence: a complete `CATALINA_BASE` directory with configuration and logs. Tomcat itself does not have to run.

## Questions

1. Which application is served from outside the `webapps` directory?
2. On which port does the connector behind the proxy listen?
3. Which user has the role for the text interface of the manager?
4. Which class caused the last failed deployment?

`report` shows the flag once all answers are correct.

## Intended path

Read `server.xml`, the context files below `conf/Catalina/localhost`, `tomcat-users.xml`, and then the stack trace down to the last `Caused by`.

## Notes for building

Write realistic stack traces with several nested causes. The user file contains invented passwords only.
