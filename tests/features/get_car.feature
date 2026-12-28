Feature: get_car
  Details of one car with tri-state equipment flags and their evidence.

  Background:
    Given the Van Mossel site has the saved detail pages

  Scenario: A used ID.3 with battery health and warranty
    When I get car "217796491-1"
    Then the car is a "used" "Volkswagen" "ID.3" for 21895 euro
    And the first registration is "2021-09-03"
    And the battery has 58 kWh and a state of health of 88 %
    And the warranty is 12 months from "warranty section"
    And the availability is "available"
    And the branch is "Van Mossel Used Cars Center Hasselt" in "3500" with coordinates
    And the branch phone is "+32 11 45 14 09"

  Scenario: A heat pump named in the equipment list
    When I get car "https://www.vanmossel.be/voorraad/12967007-1-peugeot-2008-e-2008-allure"
    Then heat_pump is true with evidence containing "warmtepomp"
    And tow_hitch is not mentioned
    And camera_360 is not mentioned

  Scenario: A demo van priced excluding VAT
    When I get car "413594954"
    Then the car is a "demo" "Ford" "Transit Courier" for 23926 euro
    And the price is excluding VAT
    And the price including VAT is 28950 euro

  Scenario: A new car has the manufacturer warranty
    When I get car "16244894-1"
    Then the car is a "new" "Dacia" "Spring" for 19749 euro
    And the warranty source mentions "manufacturer"

  Scenario: A sold car
    When I get car "999999999-1" expecting an error
    Then the error mentions "probably sold"

  Scenario: A bad id
    When I get car "abc" expecting an error
    Then the error mentions "must be an id"

  Scenario: The site returns another car
    Given the page of "111111111-1" shows car "217796491-1"
    When I get car "111111111-1" expecting an error
    Then the error mentions "another car"

  Scenario: The page is not a car page
    Given the page of "222222222-1" has no car
    When I get car "222222222-1" expecting an error
    Then the error mentions "no vehicle details"

  Scenario: The site fails
    Given the site answers "HTTP 503 for /voorraad/217796491-1"
    When I get car "217796491-1" expecting an error
    Then the error mentions "HTTP 503"

  Scenario Outline: Availability comes from the title, the deleted flag or schema.org
    Given the page of "<id>" is the ID.3 page with <change>
    When I get car "<id>"
    Then the availability is "<status>" with evidence "<evidence>"

    Examples:
      | id          | change                      | status   | evidence                         |
      | 300000001-1 | "Gereserveerd" in the title | reserved | title: Gereserveerd              |
      | 300000002-1 | "VERKOCHT" in the title     | sold     | title: VERKOCHT                  |
      | 300000003-1 | "verwacht" in the title     | expected | title: verwacht                  |
      | 300000004-1 | the deleted flag set        | sold     | page: vehicle marked deleted     |
      | 300000005-1 | availability "PreOrder"     | expected | schema.org availability: PreOrder |
      | 300000006-1 | availability "SoldOut"      | sold     | schema.org availability: SoldOut |

  Scenario: Battery health from the battery section
    When I get car "217796491-1"
    Then the battery health is 88 % from "battery section"

  Scenario: Battery health only in the title
    Given the page of "300000010-1" is the ID.3 page with no battery health item
    When I get car "300000010-1"
    Then the battery health is 88.71 % from "title: SOH 88,71%"
