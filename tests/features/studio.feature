Feature: Bring previous audio into a new production
  Scenario: Compare mixes without overwriting the parent
    Given a library with an original and an edited revision
    When I export an A/B audition
    Then both versions are available and retain distinct files

  Scenario: Find a missing file after a completed delivery
    Given a simulated delivery whose file was lost
    When I audit and repair the missing file
    Then the checksum matches and no generation is repeated

  Scenario: Budget is too small for a campaign
    Given two separate scores with one new track each
    When I run the campaign with five credits
    Then neither project is submitted

  Scenario: Retry a campaign after the first song is waiting for settlement
    Given two separate scores with one new track each
    When I lose the first receipt and resume after balance recovery
    Then both mixes are complete and the producer rendered twice in total
