Feature: list_branches
  The Van Mossel branches with address, coordinates and contact.

  Background:
    Given the Van Mossel site has the saved electric stock

  Scenario: Branches near postcode 2590
    When I list branches within 30 km of "2590"
    Then every branch is within 30 km, nearest first

  Scenario: Branches by name
    When I list branches named "used cars"
    Then every branch name contains "Used Cars"

  Scenario: All branches by name
    When I list all branches
    Then there are more than 100 branches sorted by name

  Scenario: A branch without coordinates or postcode has no distance
    Given the branch "VMV0463" has no coordinates and no postcode
    When I list branches near "2590"
    Then branch "VMV0463" has no distance and is listed last
