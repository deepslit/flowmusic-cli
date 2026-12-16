Feature: Produce music for short videos without resubmitting paid work
  Scenario: Preview a narration edit without a login
    Given a 30 second talking-head template
    When I preview the score
    Then the cues cover 30 seconds and reserve one song

  Scenario: Reuse one music bed across multiple cuts
    Given a local music source shorter than the timeline
    When I export the score offline
    Then the soundtrack has exactly 30 seconds of stereo samples

  Scenario: A campaign retries the same generation
    Given a simulated music account
    When I submit one production request twice
    Then the service renders only once

  Scenario: Precise recovery of a dual-format delivery
    Given a simulated music account
    When the second requested format fails and I resume
    Then the missing format is still required
