Feature: search_cars
  Search the Belgian Van Mossel stock with the site's own filters,
  re-check every filter locally and add straight-line distances.

  Background:
    Given the Van Mossel site has the saved electric stock

  Scenario: Electric cars near postcode 2590
    When I search with fuel "electric", postcode "2590" and radius 50 km
    Then every car is within 50 km, nearest first
    And the results contain "265406800-1" at "Van Mossel Opel Diest" for 19900 euro
    And the results contain "461410462-1" at "Van Mossel Used Cars Center Lokeren" for 19945 euro
    And no result is a "new" car
    And the site was asked for fuel "electric" and type "used,demo"
    And the site was not asked to filter by branch

  Scenario: A radius without branches asks nothing about the stock
    When I search with postcode "8670" and radius 2 km
    Then there are no results and a note says no branch is that close
    And the site was not asked for the stock

  Scenario: New cars only when asked
    When I search with types "new"
    Then every result is a "new" car

  Scenario: All types
    When I search with types "all"
    Then the results include "new" and "used" cars

  Scenario: Brand and model are resolved to the site's filter values
    When I search with brand "Opel" and model "Mokka e"
    Then every result is an "Opel" "Mokka-e"
    And the site was asked for brand "opel,opel/mokka-e"

  Scenario: A brand alone
    When I search with brand "MG"
    Then every result is an "MG" car
    And the site was asked for brand "mg"

  Scenario: A model without a brand
    When I search with model "500e"
    Then every result is a "Fiat" "500e"

  Scenario: A brand the site does not know
    When I search with brand "Trabant"
    Then there are no results and a note explains why

  Scenario: Price, km and year are sent to the site and checked again
    Given the site ignores its filters
    When I search with price 19000 to 20000 euro, at most 50000 km and year 2023 to 2023
    Then every car costs 19000 to 20000 euro, has at most 50000 km and is from 2023
    And the site was asked for price "15702-20000", odometer "0-50000" and year "2023-2023"

  Scenario: Cars without a price are dropped when a price is asked
    Given car 2 has no price
    When I search with price 19000 to 20000 euro, at most 50000 km and year 2023 to 2023
    Then the results do not contain car 2

  Scenario: Cars of another fuel or type are dropped even when the site sends them
    Given the site ignores its filters
    And car 3 is a petrol car
    When I search with fuel "electric", postcode "2590" and radius 50 km
    Then the results do not contain car 3
    And the results contain "461410462-1" at "Van Mossel Used Cars Center Lokeren" for 19945 euro

  Scenario: Every page is read
    Given the stock is copied to 60 cars
    When I search with types "all"
    Then 60 cars are found over 3 pages
    And the result is not marked incomplete

  Scenario: Duplicates are merged and the walk ends at the last page
    Given the stock is copied to 60 cars
    And car 30 repeats car 3
    When I search with types "all"
    Then 59 cars are found over 4 pages

  Scenario: The page limit stops a long walk
    Given the stock is copied to 60 cars
    And the page limit is 2
    When I search with types "all"
    Then the result says it was truncated after 2 pages

  Scenario: A page that adds nothing ends the walk
    Given the stock is copied to 60 cars
    And the site repeats page 1 forever
    When I search with types "all"
    Then 23 cars are found over 2 pages
    And the result says 23 of 60 cars were found

  Scenario: Without a postcode results are sorted by price, unpriced last
    Given car 1 has no price
    When I search with types "all"
    Then the results are sorted by price with car 1 last

  Scenario: A branch without coordinates falls back to its postcode
    Given the branch "VMV0463" has no coordinates
    When I search with fuel "electric", postcode "2590" and radius 50 km
    Then the results contain "265406800-1" at "Van Mossel Opel Diest" for 19900 euro

  Scenario: A car whose branch is unknown has no distance
    Given car 3 is sold by an unknown branch
    When I search with fuel "electric", postcode "2590" and radius 50 km
    Then the results do not contain car 3
    When I search with postcode "2590"
    Then car 3 has no distance and is listed last

  Scenario Outline: Bad arguments
    When I search with <args> expecting an error
    Then the error mentions "<text>"

    Examples:
      | args                 | text               |
      | radius 10 km only    | requires postcode  |
      | postcode "0000"      | unknown Belgian    |
      | fuel "steam"         | unknown fuel       |
      | types "vintage"      | unknown type       |

  Scenario: The site fails
    Given the site answers "HTTP 429 for /voorraad: the site is rate-limiting"
    When I search with types "all" expecting an error
    Then the error mentions "rate-limiting"

  Scenario: The site sends a page without a stock list
    Given the site sends pages without a stock list
    When I search with types "all" expecting an error
    Then the error mentions "no vehicle list"

  Scenario: Cars the title marks as expected are flagged and can be left out
    Given car 3 has "verwacht" in its version
    When I search with fuel "electric", postcode "2590" and radius 50 km
    Then car 3 has availability "expected" with evidence "version: verwacht"
    And car 4 has no availability hint
    When I search with fuel "electric", postcode "2590", radius 50 km and only available cars
    Then the results do not contain car 3
    And the results contain "461410462-1" at "Van Mossel Used Cars Center Lokeren" for 19945 euro

  Scenario: Prices excluding VAT are compared with VAT added
    Given car 3 costs 19000 euro excluding VAT
    When I search with price 19000 to 20000 euro, at most 50000 km and year 2023 to 2023
    Then the results do not contain car 3
    When I search with types "all"
    Then car 3 costs 22990 euro including VAT

  Scenario: Battery health only in the version text
    Given car 3 has "SOH 96,5%" in its version
    When I search with fuel "electric", postcode "2590" and radius 50 km
    Then car 3 has a battery health of 96.5 %
