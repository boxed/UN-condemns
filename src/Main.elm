module Main exposing (main)

{-| Scatter plot of ongoing armed conflicts:
x = number killed (log scale), y = number of UN condemnations.

Condemnations are counted from the actual UN resolution texts (resolutions
whose body contains "condemn" and mentions the conflict's country), separately
for the Security Council and the General Assembly, and the y-axis can toggle
between Security Council, General Assembly, or both combined.

Conflicts can be multi-selected (clicking a dot toggles it); a selection dims
everything else. The metric and selection are mirrored into the URL query so a
view can be shared by copying the link.

Data is fetched at runtime from the committed data.json snapshot produced by
the Python scrapers.
-}

import Browser
import Browser.Navigation as Nav
import Char
import Dict
import Html exposing (Html, a, div, h1, p, span, text)
import Html.Attributes as A
import Html.Events as HE
import Http
import Json.Decode as D
import Set exposing (Set)
import Svg exposing (Svg, circle, g, line, svg)
import Svg.Attributes as S
import Svg.Events exposing (onClick, onMouseOut, onMouseOver)
import Url exposing (Url)



-- MODEL


type alias Conflict =
    { name : String
    , country : String
    , killed : Int
    , state : List String
    , about : List String
    , alt : List String
    , scAvailable : Bool
    , gaAvailable : Bool
    , hrcAvailable : Bool
    , deathsUrl : String
    }


type alias Data =
    { generated : String
    , sourceDeaths : String
    , sourceSc : String
    , sourceGa : String
    , sourceHrc : String
    , coverage : Coverage
    , other : List String
    , otherAlt : List String
    , otherStates : List ( String, List String )
    , otherGroups : List ( String, List String )
    , countryTotals : List Conflict
    , years : Dict.Dict String Int
    , conflicts : List Conflict
    , sourceChr : String
    , series : Dict.Dict String String
    }


{-| Where every "condemn" resolution's target falls — shown as a transparency
note so the uncategorized share is visible. -}
type alias Coverage =
    { total : Int
    , chart : Int
    , otherState : Int
    , nonState : Int
    , noTarget : Int
    , topOther : List ( String, Int )
    , topNonState : List ( String, Int )
    }


{-| Which UN body's condemnations to count. Filtered by resolution symbol
prefix (S/RES, A/RES, A/HRC). -}
type Chamber
    = AllBodies
    | SecurityCouncil
    | GeneralAssembly
    | HumanRights


{-| What a conflict's bar counts:
  - StateOnly: resolutions condemning the country's own government/forces.
  - InCountry: resolutions whose condemnation concerns the country's situation
    (any perpetrator — armed groups, "all parties", an external aggressor).
  - Both: the union (default). -}
type Scope
    = StateOnly
    | InCountry
    | BothScope


{-| Whether each dot is one conflict, or one country (its conflicts aggregated:
deaths summed, condemnation resolutions unioned). -}
type GroupBy
    = ByConflict
    | ByCountry


{-| Scatter (killed vs condemnations) or a sorted bar chart of condemnations by
country. -}
type ViewMode
    = Scatter
    | Bars


{-| What is currently highlighted. `country` drives dot highlighting (set by
hovering either a dot or a list entry); `conflict` is the specific dot under the
cursor, used for its floating label. -}
type alias Hover =
    { country : Maybe String
    , conflict : Maybe Conflict
    }


noHover : Hover
noHover =
    { country = Nothing, conflict = Nothing }


{-| Selection is a set of conflict names so it survives data reloads and is easy
to put in a URL. -}
type alias UIState =
    { hover : Hover
    , selected : Set String
    , countries : Set String
    , chamber : Chamber
    , scope : Scope
    , includeAlt : Bool
    , groupBy : GroupBy
    , viewMode : ViewMode
    , yearFrom : Int
    , yearTo : Int
    , showHidden : Bool
    , expanded : Set String
    , selectedBar : Maybe String
    , collapse : Bool
    , series : Dict.Dict String String
    }


type State
    = Loading
    | Failed String
    | Loaded Data UIState


type alias Model =
    { key : Nav.Key
    , url : Url
    , state : State
    }


type Msg
    = GotData (Result Http.Error Data)
    | HoverConflict (Maybe Conflict)
    | HoverCountry (Maybe String)
    | ToggleSelect Conflict
    | ToggleCountry String
    | RemoveSelect String
    | ClearSelection
    | SetChamber Chamber
    | SetScope Scope
    | ToggleAlt
    | SetGroupBy GroupBy
    | SetView ViewMode
    | SetYearFrom Int
    | SetYearTo Int
    | SelectBar String
    | ToggleCollapse
    | ToggleHidden
    | ToggleExpand String
    | NoOp
    | UrlChanged Url
    | LinkClicked Browser.UrlRequest


init : () -> Url -> Nav.Key -> ( Model, Cmd Msg )
init _ url key =
    ( { key = key, url = url, state = Loading }
    , Http.get { url = "data.json", expect = Http.expectJson GotData dataDecoder }
    )



-- DECODERS


dataDecoder : D.Decoder Data
dataDecoder =
    D.map8 Data
        (D.field "generated" D.string)
        (D.field "source_deaths" D.string)
        (D.field "source_sc" D.string)
        (D.field "source_ga" D.string)
        (D.field "source_hrc" D.string)
        (D.field "coverage" coverageDecoder)
        (D.field "other" (D.list D.string))
        (D.field "other_alt" (D.list D.string))
        |> andMap (D.field "other_states" (D.keyValuePairs (D.list D.string)))
        |> andMap (D.field "other_groups" (D.list (D.map2 Tuple.pair (D.index 0 D.string) (D.index 1 (D.list D.string)))))
        |> andMap (D.field "country_totals" (D.list conflictDecoder))
        |> andMap (D.field "years" (D.dict D.int))
        |> andMap (D.field "conflicts" (D.list conflictDecoder))
        |> andMap (D.field "source_chr" D.string)
        |> andMap (D.field "series" (D.dict D.string))


coverageDecoder : D.Decoder Coverage
coverageDecoder =
    let
        pair =
            D.map2 Tuple.pair (D.index 0 D.string) (D.index 1 D.int)
    in
    D.map7 Coverage
        (D.field "total" D.int)
        (D.field "chart" D.int)
        (D.field "other_state" D.int)
        (D.field "non_state" D.int)
        (D.field "no_target" D.int)
        (D.field "top_other_states" (D.list pair))
        (D.field "top_non_state" (D.list pair))


conflictDecoder : D.Decoder Conflict
conflictDecoder =
    D.map8 Conflict
        (D.field "name" D.string)
        (D.field "country" D.string)
        (D.field "killed" D.int)
        (D.field "state" (D.list D.string))
        (D.field "about" (D.list D.string))
        (D.field "alt" (D.list D.string))
        (D.field "sc_available" D.bool)
        (D.field "ga_available" D.bool)
        |> andMap (D.field "hrc_available" D.bool)
        |> andMap (D.field "deaths_url" D.string)


{-| Conflict has more fields than Json.Decode's map8, so the rest are applied
with this applicative combinator. -}
andMap : D.Decoder a -> D.Decoder (a -> b) -> D.Decoder b
andMap =
    D.map2 (|>)



-- UPDATE


update : Msg -> Model -> ( Model, Cmd Msg )
update msg model =
    case msg of
        GotData (Ok data) ->
            let
                fromUrl =
                    parseQuery model.url data.conflicts (yearBounds data)
            in
            ( { model | state = Loaded data { hover = noHover, selected = fromUrl.selected, countries = fromUrl.countries, chamber = fromUrl.chamber, scope = fromUrl.scope, includeAlt = fromUrl.includeAlt, groupBy = fromUrl.groupBy, viewMode = fromUrl.viewMode, yearFrom = fromUrl.yearFrom, yearTo = fromUrl.yearTo, showHidden = False, expanded = Set.empty, selectedBar = fromUrl.selectedBar, collapse = fromUrl.collapse, series = data.series } }
            , Cmd.none
            )

        GotData (Err err) ->
            ( { model | state = Failed (httpErrorToString err) }, Cmd.none )

        HoverConflict mc ->
            updateUI False (\ui -> { ui | hover = { country = Maybe.map .country mc, conflict = mc } }) model

        HoverCountry mc ->
            updateUI False (\ui -> { ui | hover = { country = mc, conflict = Nothing } }) model

        ToggleSelect c ->
            updateUI True (\ui -> { ui | selected = toggle c.name ui.selected }) model

        ToggleCountry country ->
            updateUI True (\ui -> { ui | countries = toggle country ui.countries }) model

        RemoveSelect name ->
            updateUI True (\ui -> { ui | selected = Set.remove name ui.selected }) model

        ClearSelection ->
            updateUI True (\ui -> { ui | selected = Set.empty, countries = Set.empty }) model

        SetChamber chamber ->
            updateUI True (\ui -> { ui | chamber = chamber }) model

        SetScope scope ->
            updateUI True (\ui -> { ui | scope = scope }) model

        ToggleAlt ->
            updateUI True (\ui -> { ui | includeAlt = not ui.includeAlt }) model

        SetGroupBy groupBy ->
            updateUI True (\ui -> { ui | groupBy = groupBy }) model

        SetView viewMode ->
            updateUI True (\ui -> { ui | viewMode = viewMode }) model

        SetYearFrom y ->
            updateUI True (\ui -> { ui | yearFrom = Basics.min y ui.yearTo }) model

        SetYearTo y ->
            updateUI True (\ui -> { ui | yearTo = Basics.max y ui.yearFrom }) model

        ToggleCollapse ->
            updateUI True (\ui -> { ui | collapse = not ui.collapse }) model

        SelectBar name ->
            updateUI True
                (\ui ->
                    { ui
                        | selectedBar =
                            if ui.selectedBar == Just name then
                                Nothing

                            else
                                Just name
                    }
                )
                model

        ToggleHidden ->
            updateUI False (\ui -> { ui | showHidden = not ui.showHidden }) model

        ToggleExpand name ->
            updateUI False (\ui -> { ui | expanded = toggle name ui.expanded }) model

        NoOp ->
            ( model, Cmd.none )

        UrlChanged url ->
            case model.state of
                Loaded data ui ->
                    let
                        fromUrl =
                            parseQuery url data.conflicts (yearBounds data)
                    in
                    ( { model | url = url, state = Loaded data { ui | selected = fromUrl.selected, countries = fromUrl.countries, chamber = fromUrl.chamber, scope = fromUrl.scope, includeAlt = fromUrl.includeAlt, groupBy = fromUrl.groupBy, viewMode = fromUrl.viewMode, yearFrom = fromUrl.yearFrom, yearTo = fromUrl.yearTo, selectedBar = fromUrl.selectedBar, collapse = fromUrl.collapse } }
                    , Cmd.none
                    )

                _ ->
                    ( { model | url = url }, Cmd.none )

        LinkClicked (Browser.Internal url) ->
            ( model, Nav.pushUrl model.key (Url.toString url) )

        LinkClicked (Browser.External href) ->
            ( model, Nav.load href )


{-| Apply a change to the UI state. When `syncUrl` is true (selection / metric
changes — not hover), mirror the new state into the URL query. -}
updateUI : Bool -> (UIState -> UIState) -> Model -> ( Model, Cmd Msg )
updateUI syncUrl fn model =
    case model.state of
        Loaded data ui ->
            let
                newUi =
                    fn ui

                cmd =
                    if syncUrl then
                        Nav.replaceUrl model.key (Url.toString { url | query = Just (buildQuery newUi) })

                    else
                        Cmd.none

                url =
                    model.url
            in
            ( { model | state = Loaded data newUi }, cmd )

        _ ->
            ( model, Cmd.none )


toggle : comparable -> Set comparable -> Set comparable
toggle x set =
    if Set.member x set then
        Set.remove x set

    else
        Set.insert x set


httpErrorToString : Http.Error -> String
httpErrorToString err =
    case err of
        Http.BadUrl u ->
            "Bad URL: " ++ u

        Http.Timeout ->
            "Request timed out"

        Http.NetworkError ->
            "Network error (is data.json being served?)"

        Http.BadStatus code ->
            "HTTP " ++ String.fromInt code

        Http.BadBody m ->
            "Could not parse data.json: " ++ m



-- URL STATE


buildQuery : UIState -> String
buildQuery ui =
    "chamber="
        ++ chamberParam ui.chamber
        ++ "&scope="
        ++ scopeParam ui.scope
        ++ "&alt="
        ++ (if ui.includeAlt then
                "1"

            else
                "0"
           )
        ++ "&group="
        ++ (if ui.groupBy == ByCountry then
                "country"

            else
                "conflict"
           )
        ++ "&view="
        ++ (if ui.viewMode == Bars then
                "bars"

            else
                "scatter"
           )
        ++ "&from="
        ++ String.fromInt ui.yearFrom
        ++ "&to="
        ++ String.fromInt ui.yearTo
        ++ "&collapse="
        ++ (if ui.collapse then
                "1"

            else
                "0"
           )
        ++ "&bar="
        ++ Url.percentEncode (Maybe.withDefault "" ui.selectedBar)
        ++ "&sel="
        ++ encodeSet ui.selected
        ++ "&cty="
        ++ encodeSet ui.countries


encodeSet : Set String -> String
encodeSet s =
    Set.toList s |> List.map Url.percentEncode |> String.join ","


{-| Full span of resolution years present in the data — the slider's bounds. -}
yearBounds : Data -> ( Int, Int )
yearBounds data =
    let
        vals =
            Dict.values data.years
    in
    ( List.minimum vals |> Maybe.withDefault 1946
    , List.maximum vals |> Maybe.withDefault 2025
    )


{-| Keep only symbols whose adoption year falls in [from, to]. Symbols with no
known year (rare) are kept regardless, so they're never silently dropped. -}
filterSyms : Dict.Dict String Int -> Int -> Int -> List String -> List String
filterSyms years from to =
    List.filter
        (\s ->
            case Dict.get s years of
                Just y ->
                    y >= from && y <= to

                Nothing ->
                    True
        )


{-| Narrow every resolution list in the data to the selected year range, so the
charts (which count those lists) update as the slider moves. -}
applyYears : Int -> Int -> Data -> Data
applyYears from to data =
    let
        keep =
            filterSyms data.years from to

        narrow c =
            { c | state = keep c.state, about = keep c.about, alt = keep c.alt }
    in
    { data
        | conflicts = List.map narrow data.conflicts
        , countryTotals = List.map narrow data.countryTotals
        , otherStates = List.map (\( n, syms ) -> ( n, keep syms )) data.otherStates
        , otherGroups = List.map (\( n, syms ) -> ( n, keep syms )) data.otherGroups
        , other = keep data.other
        , otherAlt = keep data.otherAlt
    }


{-| Read metric + selection + sticky countries back out of the URL, keeping
only names/countries that exist in the loaded data. -}
parseQuery : Url -> List Conflict -> ( Int, Int ) -> { chamber : Chamber, scope : Scope, includeAlt : Bool, groupBy : GroupBy, viewMode : ViewMode, yearFrom : Int, yearTo : Int, collapse : Bool, selectedBar : Maybe String, selected : Set String, countries : Set String }
parseQuery url conflicts ( yearLo, yearHi ) =
    let
        params =
            url.query
                |> Maybe.withDefault ""
                |> String.split "&"
                |> List.filterMap
                    (\part ->
                        case String.split "=" part of
                            k :: rest ->
                                Just ( k, String.join "=" rest )

                            [] ->
                                Nothing
                    )
                |> Dict.fromList

        decodeSet key valid =
            Dict.get key params
                |> Maybe.withDefault ""
                |> String.split ","
                |> List.filterMap Url.percentDecode
                |> List.filter (\n -> Set.member n valid)
                |> Set.fromList

        validCountries =
            conflicts |> List.map .country |> Set.fromList

        -- selection may be a conflict name (ungrouped), a country (grouped),
        -- or the synthetic "Other" category
        validNames =
            Set.union (conflicts |> List.map .name |> Set.fromList) validCountries
                |> Set.insert otherName

        yearParam key default =
            Dict.get key params |> Maybe.andThen String.toInt |> Maybe.withDefault default |> clamp yearLo yearHi

        rawFrom =
            yearParam "from" yearLo

        rawTo =
            yearParam "to" yearHi
    in
    { chamber = Dict.get "chamber" params |> Maybe.map chamberFromParam |> Maybe.withDefault AllBodies
    , scope = Dict.get "scope" params |> Maybe.map scopeFromParam |> Maybe.withDefault BothScope
    , includeAlt = Dict.get "alt" params == Just "1"
    , groupBy =
        if Dict.get "group" params == Just "country" then
            ByCountry

        else
            ByConflict
    , viewMode =
        if Dict.get "view" params == Just "scatter" then
            Scatter

        else
            Bars
    , yearFrom = Basics.min rawFrom rawTo
    , yearTo = Basics.max rawFrom rawTo
    , collapse = Dict.get "collapse" params == Just "1"
    , selectedBar =
        case Dict.get "bar" params |> Maybe.andThen Url.percentDecode of
            Just "" ->
                Nothing

            other ->
                other
    , selected = decodeSet "sel" validNames
    , countries = decodeSet "cty" validCountries
    }


chamberParam : Chamber -> String
chamberParam chamber =
    case chamber of
        AllBodies ->
            "all"

        SecurityCouncil ->
            "sc"

        GeneralAssembly ->
            "ga"

        HumanRights ->
            "hrc"


chamberFromParam : String -> Chamber
chamberFromParam s =
    case s of
        "sc" ->
            SecurityCouncil

        "ga" ->
            GeneralAssembly

        "hrc" ->
            HumanRights

        _ ->
            AllBodies


scopeParam : Scope -> String
scopeParam scope =
    case scope of
        StateOnly ->
            "state"

        InCountry ->
            "in"

        BothScope ->
            "both"


scopeFromParam : String -> Scope
scopeFromParam s =
    case s of
        "state" ->
            StateOnly

        "in" ->
            InCountry

        _ ->
            BothScope



-- METRIC HELPERS


{-| Count symbols, or — when collapsing repeats — the distinct recurring series
they belong to (a symbol with no known series counts as its own). -}
countSeries : Bool -> Dict.Dict String String -> List String -> Int
countSeries collapse series syms =
    if collapse then
        syms |> List.map (\s -> Dict.get s series |> Maybe.withDefault s) |> Set.fromList |> Set.size

    else
        List.length syms


metricValue : Bool -> Dict.Dict String String -> Chamber -> Scope -> Bool -> Conflict -> Int
metricValue collapse series chamber scope includeAlt c =
    resolutions chamber scope includeAlt c |> List.map Tuple.second |> countSeries collapse series


{-| Resolution symbols to show/count for the current chamber + scope +
alt-wording setting (deduped). Each is tagged with the body it came from (by
symbol prefix) for display. -}
resolutions : Chamber -> Scope -> Bool -> Conflict -> List ( String, String )
resolutions chamber scope includeAlt c =
    let
        scoped =
            case scope of
                StateOnly ->
                    c.state

                InCountry ->
                    c.about

                BothScope ->
                    c.state ++ c.about

        softer =
            if includeAlt then
                c.alt

            else
                []
    in
    (scoped ++ softer)
        |> Set.fromList
        |> Set.toList
        |> List.filter (inChamber chamber)
        |> List.map (\s -> ( bodyTag s ++ " ", s ))


inChamber : Chamber -> String -> Bool
inChamber chamber symbol =
    case chamber of
        AllBodies ->
            True

        SecurityCouncil ->
            String.startsWith "S/RES" symbol

        GeneralAssembly ->
            String.startsWith "A/RES" symbol

        HumanRights ->
            String.startsWith "A/HRC" symbol || String.startsWith "E/CN.4" symbol


bodyTag : String -> String
bodyTag symbol =
    if String.startsWith "S/RES" symbol then
        "SC"

    else if String.startsWith "A/HRC" symbol then
        "HRC"

    else if String.startsWith "E/CN.4" symbol then
        "CHR"

    else
        "GA"


chamberLabel : Chamber -> String
chamberLabel chamber =
    case chamber of
        AllBodies ->
            "UN (all bodies)"

        SecurityCouncil ->
            "Security Council"

        GeneralAssembly ->
            "General Assembly"

        HumanRights ->
            "Human Rights Council / Commission"



-- VIEW


view : Model -> Browser.Document Msg
view model =
    { title = "UN condemnation statistics"
    , body = [ viewBody model ]
    }


viewBody : Model -> Html Msg
viewBody model =
    div [ A.style "font-family" "system-ui, sans-serif", A.style "max-width" "1000px", A.style "margin" "0 auto", A.style "padding" "1.5rem" ]
        [ h1 [ A.style "margin-bottom" "0.25rem" ] [ text "UN condemnation statistics" ]
        , p [ A.style "color" "#555", A.style "margin-top" "0" ]
            [ text "Each dot is an ongoing armed conflict. Horizontal: cumulative deaths (log scale). "
            , text "Vertical: number of UN resolutions condemning the conflict — by default, any condemnation concerning the country (its government, armed groups within it, or an aggressor against it), determined by an LLM reading each resolution's condemnation clauses. Use \"Count\" to switch between condemnations of the state itself, acts in the country, or both."
            ]
        , p [ A.style "margin" "0.2rem 0 0.6rem" ]
            [ a
                [ A.href "https://github.com/boxed/UN-condemns/issues"
                , A.target "_blank"
                , A.rel "noopener"
                , A.style "display" "inline-block"
                , A.style "font-size" "0.8rem"
                , A.style "color" "#b35900"
                , A.style "text-decoration" "none"
                , A.style "border" "1px solid #e6c9a8"
                , A.style "border-radius" "999px"
                , A.style "padding" "2px 10px"
                , A.style "background" "#fdf6ec"
                ]
                [ text "⚠ Spot a data problem? Report it on GitHub ↗" ]
            ]
        , case model.state of
            Loading ->
                p [] [ text "Loading…" ]

            Failed reason ->
                p [ A.style "color" "#b00" ] [ text ("Failed to load data: " ++ reason) ]

            Loaded data ui ->
                let
                    fdata =
                        applyYears ui.yearFrom ui.yearTo data

                    points =
                        (case ui.groupBy of
                            ByCountry ->
                                groupByCountry fdata.conflicts

                            ByConflict ->
                                fdata.conflicts
                        )
                            ++ [ otherCategory fdata ]

                    visible =
                        List.filter (isAvailable ui.chamber) points

                    hidden =
                        List.filter (not << isAvailable ui.chamber) points
                in
                div []
                    ([ viewToggle ui.viewMode
                     , chamberToggle ui.chamber
                     , scopeToggle ui.scope
                     , altToggle ui.includeAlt
                     , collapseToggle ui.collapse
                     , yearSlider (yearBounds data) ui.yearFrom ui.yearTo
                     ]
                        ++ (case ui.viewMode of
                                Scatter ->
                                    [ groupToggle ui.groupBy
                                    , hiddenNote ui.chamber (List.length hidden)
                                    , chart visible ui
                                    , selectionPanel points ui
                                    , countryList visible ui
                                    , otherChip ui fdata
                                    , coverageNote data.coverage
                                    , footer data
                                    , if ui.showHidden then
                                        hiddenPopup ui.chamber hidden

                                      else
                                        text ""
                                    ]

                                Bars ->
                                    [ barChart fdata ui
                                    , coverageNote data.coverage
                                    , footer data
                                    ]
                           )
                    )
        ]


viewToggle : ViewMode -> Html Msg
viewToggle current =
    div [ A.style "display" "flex", A.style "gap" "6px", A.style "align-items" "center", A.style "margin" "0.5rem 0" ]
        [ span [ A.style "color" "#555", A.style "font-size" "0.85rem", A.style "margin-right" "4px" ] [ text "View:" ]
        , pillButton (current == Bars) (SetView Bars) "Bars (condemnations by country)"
        , pillButton (current == Scatter) (SetView Scatter) "Scatter (killed vs. condemnations)"
        ]


{-| Dual-thumb range slider for the resolution-year window (both ends
inclusive). Two overlaid native range inputs whose thumbs stay individually
grabbable; the update handlers keep `from <= to`. -}
yearSlider : ( Int, Int ) -> Int -> Int -> Html Msg
yearSlider ( lo, hi ) from to =
    let
        span_ =
            toFloat (Basics.max 1 (hi - lo))

        pct v =
            100 * toFloat (v - lo) / span_

        rangeInput val msg =
            Html.input
                [ A.type_ "range"
                , A.min (String.fromInt lo)
                , A.max (String.fromInt hi)
                , A.step "1"
                , A.value (String.fromInt val)
                , HE.onInput (\s -> String.toInt s |> Maybe.map msg |> Maybe.withDefault NoOp)
                ]
                []
    in
    div [ A.style "display" "flex", A.style "align-items" "center", A.style "gap" "10px", A.style "margin" "0.6rem 0" ]
        [ Html.node "style" [] [ text dualRangeCss ]
        , span [ A.style "color" "#555", A.style "font-size" "0.85rem", A.style "margin-right" "4px" ] [ text "Years:" ]
        , span [ A.style "font-size" "0.8rem", A.style "color" "#333", A.style "width" "30px", A.style "text-align" "right" ] [ text (String.fromInt from) ]
        , div [ A.class "yr" ]
            [ div [ A.class "yr-track" ] []
            , div
                [ A.class "yr-fill"
                , A.style "left" (String.fromFloat (pct from) ++ "%")
                , A.style "width" (String.fromFloat (pct to - pct from) ++ "%")
                ]
                []
            , rangeInput from SetYearFrom
            , rangeInput to SetYearTo
            ]
        , span [ A.style "font-size" "0.8rem", A.style "color" "#333", A.style "width" "30px" ] [ text (String.fromInt to) ]
        ]


dualRangeCss : String
dualRangeCss =
    """
.yr { position: relative; height: 24px; width: 300px; flex: none; }
.yr-track { position: absolute; top: 10px; left: 0; right: 0; height: 4px; background: #e0e0e0; border-radius: 2px; }
.yr-fill { position: absolute; top: 10px; height: 4px; background: #1a73e8; border-radius: 2px; }
.yr input[type=range] { position: absolute; top: 0; left: 0; width: 100%; height: 24px; margin: 0; background: none; pointer-events: none; -webkit-appearance: none; appearance: none; }
.yr input[type=range]:focus { outline: none; }
.yr input[type=range]::-webkit-slider-runnable-track { height: 4px; background: transparent; }
.yr input[type=range]::-moz-range-track { height: 4px; background: transparent; }
.yr input[type=range]::-webkit-slider-thumb { -webkit-appearance: none; appearance: none; pointer-events: all; height: 16px; width: 16px; margin-top: -6px; border-radius: 50%; background: #1a73e8; border: 2px solid #fff; box-shadow: 0 0 2px rgba(0,0,0,0.45); cursor: pointer; }
.yr input[type=range]::-moz-range-thumb { pointer-events: all; height: 16px; width: 16px; border-radius: 50%; background: #1a73e8; border: 2px solid #fff; cursor: pointer; }
"""


{-| Sorted bar chart of who/what the UN condemns: charted conflict countries
(coloured, respecting scope/wording), condemned non-charted states (grey), and
everything tied to no country split into ideology / theme groups (slate). -}
barChart : Data -> UIState -> Html Msg
barChart data ui =
    let
        countByChamber syms =
            List.filter (inChamber ui.chamber) syms |> countSeries ui.collapse ui.series

        chartBars =
            data.countryTotals
                |> List.map (\c -> ( c.country, metricValue ui.collapse ui.series ui.chamber ui.scope ui.includeAlt c, colorFor c.country ))

        otherBars =
            data.otherStates
                |> List.map (\( name, syms ) -> ( name, countByChamber syms, "#9aa0a6" ))

        groupBars =
            data.otherGroups
                |> List.map (\( name, syms ) -> ( name, countByChamber syms, "#6b7280" ))

        bars =
            (chartBars ++ otherBars ++ groupBars)
                |> List.filter (\( _, n, _ ) -> n > 0)
                |> List.sortBy (\( _, n, _ ) -> -n)

        maxC =
            bars |> List.map (\( _, n, _ ) -> n) |> List.maximum |> Maybe.withDefault 1 |> toFloat
    in
    div [ A.style "margin" "0.5rem 0 1rem" ]
        [ p [ A.style "color" "#555", A.style "font-size" "0.85rem", A.style "margin" "0 0 0.6rem" ]
            [ text ("What the UN condemns — " ++ chamberLabel ui.chamber ++ ", highest first. Charted conflict countries in colour; other condemned states in grey; condemnations tied to no country split by ideology / theme (armed-group ideology, terrorism, racism, torture…) in slate. Click any bar to list the resolutions behind it. (Veto powers and well-shielded states — China, Saudi Arabia — never appear.)") ]
        , div [] (List.map (barRow maxC ui.selectedBar) bars)
        , barDetail data ui
        ]


barRow : Float -> Maybe String -> ( String, Int, String ) -> Html Msg
barRow maxC selected ( name, count, color ) =
    let
        isSel =
            selected == Just name
    in
    div
        [ HE.onClick (SelectBar name)
        , A.style "display" "flex"
        , A.style "align-items" "center"
        , A.style "gap" "8px"
        , A.style "padding" "1px 0"
        , A.style "cursor" "pointer"
        , A.style "background"
            (if isSel then
                "#eef3fb"

             else
                "transparent"
            )
        ]
        [ div
            [ A.style "width" "210px"
            , A.style "text-align" "right"
            , A.style "overflow" "hidden"
            , A.style "text-overflow" "ellipsis"
            , A.style "white-space" "nowrap"
            , A.style "font-size" "0.8rem"
            , A.style "color" "#333"
            , A.style "font-weight"
                (if isSel then
                    "600"

                 else
                    "400"
                )
            ]
            [ text name ]
        , div [ A.style "flex" "1", A.style "background" "#f3f3f3", A.style "border-radius" "2px" ]
            [ div
                [ A.style "width" (String.fromFloat (100 * toFloat count / maxC) ++ "%")
                , A.style "background" color
                , A.style "height" "14px"
                , A.style "border-radius" "2px"
                , A.style "min-width" "1px"
                ]
                []
            ]
        , div [ A.style "width" "34px", A.style "text-align" "right", A.style "font-size" "0.8rem", A.style "color" "#555" ] [ text (String.fromInt count) ]
        ]


{-| Resolutions behind a clicked bar — looked up by name across charted
countries, other states, and ideology/theme groups (all already year-filtered). -}
barResolutions : Data -> UIState -> String -> List ( String, String )
barResolutions data ui name =
    let
        chamberSyms syms =
            syms
                |> List.filter (inChamber ui.chamber)
                |> List.sort
                |> List.map (\s -> ( bodyTag s ++ " ", s ))
    in
    case List.head (List.filter (\c -> c.country == name) data.countryTotals) of
        Just c ->
            resolutions ui.chamber ui.scope ui.includeAlt c

        Nothing ->
            case List.head (List.filter (\( n, _ ) -> n == name) (data.otherStates ++ data.otherGroups)) of
                Just ( _, syms ) ->
                    chamberSyms syms

                Nothing ->
                    []


barDetail : Data -> UIState -> Html Msg
barDetail data ui =
    case ui.selectedBar of
        Nothing ->
            text ""

        Just name ->
            let
                res =
                    barResolutions data ui name

                seriesRows =
                    res
                        |> List.foldr (\( _, s ) acc -> Dict.update (Dict.get s ui.series |> Maybe.withDefault s) (\m -> Just (1 + Maybe.withDefault 0 m)) acc) Dict.empty
                        |> Dict.toList
                        |> List.sortBy (\( _, n ) -> -n)

                heading =
                    if ui.collapse then
                        name ++ " — " ++ String.fromInt (List.length seriesRows) ++ " recurring series (" ++ String.fromInt (List.length res) ++ " resolutions)"

                    else
                        name ++ " — " ++ String.fromInt (List.length res) ++ " resolution(s)"

                body =
                    if ui.collapse then
                        List.map
                            (\( title, n ) ->
                                div [ A.style "padding" "1px 0" ]
                                    [ text title
                                    , span [ A.style "color" "#888" ] [ text (" ×" ++ String.fromInt n) ]
                                    ]
                            )
                            seriesRows

                    else
                        List.map resolutionItem (List.take 300 res)
            in
            div [ A.style "margin" "0.8rem 0 0", A.style "padding" "0.6rem 0.8rem", A.style "background" "#f7f9fc", A.style "border" "1px solid #e2e8f0", A.style "border-radius" "4px" ]
                [ div [ A.style "display" "flex", A.style "justify-content" "space-between", A.style "align-items" "baseline", A.style "margin-bottom" "0.4rem" ]
                    [ span [ A.style "font-weight" "600", A.style "font-size" "0.9rem" ] [ text heading ]
                    , span [ HE.onClick (SelectBar name), A.style "cursor" "pointer", A.style "color" "#888", A.style "font-size" "0.85rem" ] [ text "close ✕" ]
                    ]
                , div [ A.style "font-size" "0.8rem", A.style "column-width" "230px" ] body
                ]


isAvailable : Chamber -> Conflict -> Bool
isAvailable chamber c =
    case chamber of
        AllBodies ->
            c.scAvailable || c.gaAvailable || c.hrcAvailable

        SecurityCouncil ->
            c.scAvailable

        GeneralAssembly ->
            c.gaAvailable

        HumanRights ->
            c.hrcAvailable


{-| Collapse a country's conflicts into one synthetic point: deaths summed,
condemnation-symbol lists unioned. -}
groupByCountry : List Conflict -> List Conflict
groupByCountry conflicts =
    conflicts
        |> List.foldr (\c -> Dict.update c.country (\m -> Just (c :: Maybe.withDefault [] m))) Dict.empty
        |> Dict.toList
        |> List.map (\( country, members ) -> aggregate country members)


{-| Synthetic category for condemnations that don't target a charted country
(other states, non-state actors, no specific party). killed = 0 marks it so the
chart plots it in a separate "no death toll" gutter, off the deaths scale. -}
otherName : String
otherName =
    "Other (not a charted country)"


otherCategory : Data -> Conflict
otherCategory data =
    { name = otherName
    , country = "Other"
    , killed = 0
    , state = data.other
    , about = data.other
    , alt = data.otherAlt
    , scAvailable = True
    , gaAvailable = True
    , hrcAvailable = True
    , deathsUrl = "https://digitallibrary.un.org/"
    }


isCategory : Conflict -> Bool
isCategory c =
    c.killed <= 0


aggregate : String -> List Conflict -> Conflict
aggregate country members =
    let
        dedup get =
            members |> List.concatMap get |> Set.fromList |> Set.toList

        biggest =
            members |> List.sortBy (.killed >> negate) |> List.head
    in
    { name = country
    , country = country
    , killed = List.sum (List.map .killed members)
    , state = dedup .state
    , about = dedup .about
    , alt = dedup .alt
    , scAvailable = List.any .scAvailable members
    , gaAvailable = List.any .gaAvailable members
    , hrcAvailable = List.any .hrcAvailable members
    , deathsUrl = biggest |> Maybe.map .deathsUrl |> Maybe.withDefault ""
    }


hiddenNote : Chamber -> Int -> Html Msg
hiddenNote chamber n =
    if n <= 0 then
        text ""

    else
        p [ A.style "color" "#a06000", A.style "font-size" "0.8rem", A.style "margin" "0 0 0.4rem" ]
            [ span
                [ HE.onClick ToggleHidden
                , A.style "cursor" "pointer"
                , A.style "text-decoration" "underline"
                , A.style "font-weight" "600"
                ]
                [ text (String.fromInt n ++ " conflict(s) hidden") ]
            , text (" — no " ++ chamberLabel chamber ++ " resolution data covering their years.")
            ]


hiddenPopup : Chamber -> List Conflict -> Html Msg
hiddenPopup chamber hidden =
    div
        -- backdrop: clicking it closes the popup
        [ HE.onClick ToggleHidden
        , A.style "position" "fixed"
        , A.style "top" "0"
        , A.style "left" "0"
        , A.style "right" "0"
        , A.style "bottom" "0"
        , A.style "background" "rgba(0,0,0,0.4)"
        , A.style "display" "flex"
        , A.style "align-items" "center"
        , A.style "justify-content" "center"
        , A.style "z-index" "10"
        ]
        [ div
            -- the box itself; swallow clicks so they don't close the popup
            [ stopClick
            , A.style "background" "#fff"
            , A.style "border-radius" "10px"
            , A.style "padding" "1rem 1.25rem"
            , A.style "max-width" "560px"
            , A.style "max-height" "75vh"
            , A.style "overflow" "auto"
            , A.style "box-shadow" "0 8px 30px rgba(0,0,0,0.25)"
            ]
            [ div [ A.style "display" "flex", A.style "justify-content" "space-between", A.style "align-items" "baseline", A.style "margin-bottom" "0.5rem" ]
                [ span [ A.style "font-weight" "700" ] [ text (String.fromInt (List.length hidden) ++ " conflicts hidden") ]
                , span [ HE.onClick ToggleHidden, A.style "cursor" "pointer", A.style "color" "#999" ] [ text "✕ close" ]
                ]
            , p [ A.style "color" "#666", A.style "font-size" "0.85rem", A.style "margin" "0 0 0.6rem" ]
                [ text ("These have no " ++ chamberLabel chamber ++ " resolution data covering their years, so they're left off the chart. The values are still in data.json.") ]
            , div [] (List.map hiddenRow (List.sortBy (\c -> -c.killed) hidden))
            ]
        ]


hiddenRow : Conflict -> Html Msg
hiddenRow c =
    div [ A.style "padding" "0.3rem 0", A.style "border-top" "1px solid #eee", A.style "font-size" "0.88rem" ]
        [ a [ A.href c.deathsUrl, A.target "_blank", A.rel "noopener", A.style "font-weight" "600" ] [ text c.name ]
        , span [ A.style "color" "#666" ]
            [ text ("  ·  " ++ c.country ++ "  ·  " ++ formatInt c.killed ++ " killed") ]
        ]


stopClick : Html.Attribute Msg
stopClick =
    HE.stopPropagationOn "click" (D.succeed ( NoOp, True ))


chamberToggle : Chamber -> Html Msg
chamberToggle current =
    div [ A.style "display" "flex", A.style "gap" "6px", A.style "align-items" "center", A.style "margin" "0.5rem 0", A.style "flex-wrap" "wrap" ]
        (span [ A.style "color" "#555", A.style "font-size" "0.85rem", A.style "margin-right" "4px" ] [ text "Condemnations by:" ]
            :: List.map (toggleButton current)
                [ ( AllBodies, "All bodies" )
                , ( SecurityCouncil, "Security Council" )
                , ( GeneralAssembly, "General Assembly" )
                , ( HumanRights, "Human Rights (Council + Commission)" )
                ]
        )


altToggle : Bool -> Html Msg
altToggle on =
    div [ A.style "display" "flex", A.style "gap" "6px", A.style "align-items" "center", A.style "margin" "0.5rem 0" ]
        [ span [ A.style "color" "#555", A.style "font-size" "0.85rem", A.style "margin-right" "4px" ] [ text "Wording:" ]
        , pillButton (not on) ToggleAlt "Condemned only"
        , pillButton on ToggleAlt "+ deplored / denounced"
        ]


collapseToggle : Bool -> Html Msg
collapseToggle on =
    div [ A.style "display" "flex", A.style "gap" "6px", A.style "align-items" "center", A.style "margin" "0.5rem 0" ]
        [ span [ A.style "color" "#555", A.style "font-size" "0.85rem", A.style "margin-right" "4px" ] [ text "Repeats:" ]
        , pillButton (not on) ToggleCollapse "Every resolution"
        , pillButton on ToggleCollapse "Collapse recurring series"
        ]


groupToggle : GroupBy -> Html Msg
groupToggle current =
    div [ A.style "display" "flex", A.style "gap" "6px", A.style "align-items" "center", A.style "margin" "0.5rem 0" ]
        [ span [ A.style "color" "#555", A.style "font-size" "0.85rem", A.style "margin-right" "4px" ] [ text "Group by:" ]
        , pillButton (current == ByConflict) (SetGroupBy ByConflict) "Conflict"
        , pillButton (current == ByCountry) (SetGroupBy ByCountry) "Country"
        ]


pillButton : Bool -> Msg -> String -> Html Msg
pillButton active msg label =
    span
        [ HE.onClick msg
        , A.style "cursor" "pointer"
        , A.style "padding" "4px 12px"
        , A.style "border-radius" "14px"
        , A.style "font-size" "0.85rem"
        , A.style "border" "1px solid #1c7ed6"
        , A.style "background"
            (if active then
                "#1c7ed6"

             else
                "#fff"
            )
        , A.style "color"
            (if active then
                "#fff"

             else
                "#1c7ed6"
            )
        ]
        [ text label ]


scopeToggle : Scope -> Html Msg
scopeToggle current =
    div [ A.style "display" "flex", A.style "gap" "6px", A.style "align-items" "center", A.style "margin" "0.5rem 0", A.style "flex-wrap" "wrap" ]
        (span [ A.style "color" "#555", A.style "font-size" "0.85rem", A.style "margin-right" "4px" ] [ text "Count:" ]
            :: List.map (scopeButton current)
                [ ( BothScope, "Both" )
                , ( StateOnly, "Condemns the country (state)" )
                , ( InCountry, "Condemns acts in the country" )
                ]
        )


scopeButton : Scope -> ( Scope, String ) -> Html Msg
scopeButton current ( scope, label ) =
    let
        active =
            current == scope
    in
    span
        [ HE.onClick (SetScope scope)
        , A.style "cursor" "pointer"
        , A.style "padding" "4px 12px"
        , A.style "border-radius" "14px"
        , A.style "font-size" "0.85rem"
        , A.style "border" "1px solid #1c7ed6"
        , A.style "background"
            (if active then
                "#1c7ed6"

             else
                "#fff"
            )
        , A.style "color"
            (if active then
                "#fff"

             else
                "#1c7ed6"
            )
        ]
        [ text label ]


toggleButton : Chamber -> ( Chamber, String ) -> Html Msg
toggleButton current ( chamber, label ) =
    let
        active =
            current == chamber
    in
    span
        [ HE.onClick (SetChamber chamber)
        , A.style "cursor" "pointer"
        , A.style "padding" "4px 12px"
        , A.style "border-radius" "14px"
        , A.style "font-size" "0.85rem"
        , A.style "border" "1px solid #1c7ed6"
        , A.style "background"
            (if active then
                "#1c7ed6"

             else
                "#fff"
            )
        , A.style "color"
            (if active then
                "#fff"

             else
                "#1c7ed6"
            )
        ]
        [ text label ]


coverageNote : Coverage -> Html Msg
coverageNote c =
    let
        names pairs =
            pairs |> List.take 5 |> List.map (\( n, k ) -> n ++ " " ++ String.fromInt k) |> String.join ", "

        pct n =
            " (" ++ String.fromInt (round (100 * toFloat n / toFloat (Basics.max 1 c.total))) ++ "%)"
    in
    div
        [ A.style "margin" "0.75rem 0"
        , A.style "padding" "0.6rem 0.8rem"
        , A.style "background" "#f8f8f8"
        , A.style "border" "1px solid #eee"
        , A.style "border-radius" "8px"
        , A.style "font-size" "0.8rem"
        , A.style "color" "#555"
        ]
        [ p [ A.style "margin" "0 0 0.3rem", A.style "font-weight" "600" ]
            [ text ("Coverage: of " ++ String.fromInt c.total ++ " UN resolutions that say \u{201C}condemn\u{201D}…") ]
        , p [ A.style "margin" "0.15rem 0" ] [ text ("• " ++ String.fromInt c.chart ++ pct c.chart ++ " condemn a charted country (shown above)") ]
        , p [ A.style "margin" "0.15rem 0" ] [ text ("• " ++ String.fromInt c.otherState ++ pct c.otherState ++ " condemn another state — " ++ names c.topOther ++ " …") ]
        , p [ A.style "margin" "0.15rem 0" ] [ text ("• " ++ String.fromInt c.nonState ++ pct c.nonState ++ " condemn a non-state actor — " ++ names c.topNonState ++ " …") ]
        , p [ A.style "margin" "0.15rem 0" ] [ text ("• " ++ String.fromInt c.noTarget ++ pct c.noTarget ++ " name no specific target (generic condemnations of terrorism, violence, etc.)") ]
        ]


footer : Data -> Html Msg
footer data =
    p [ A.style "color" "#777", A.style "font-size" "0.85rem", A.style "margin-top" "1rem" ]
        [ text ("Data generated " ++ data.generated ++ ". Sources: ")
        , a [ A.href data.sourceDeaths, A.target "_blank", A.rel "noopener" ] [ text "deaths (Wikipedia)" ]
        , text ", "
        , a [ A.href data.sourceSc, A.target "_blank", A.rel "noopener" ] [ text "Security Council corpus (CR-UNSC)" ]
        , text ", "
        , a [ A.href data.sourceGa, A.target "_blank", A.rel "noopener" ] [ text "General Assembly (UN DGACM)" ]
        , text ", "
        , a [ A.href data.sourceHrc, A.target "_blank", A.rel "noopener" ] [ text "Human Rights Council (docs.un.org)" ]
        , text ", "
        , a [ A.href data.sourceChr, A.target "_blank", A.rel "noopener" ] [ text "Commission on Human Rights (OHCHR)" ]
        , text ". Condemnation targets are determined by an LLM reading each resolution's condemnation clauses (see README)."
        ]



-- CHART


width : Float
width =
    920


height : Float
height =
    560


margin : { top : Float, right : Float, bottom : Float, left : Float }
margin =
    { top = 30, right = 30, bottom = 60, left = 70 }


plotW : Float
plotW =
    width - margin.left - margin.right


plotH : Float
plotH =
    height - margin.top - margin.bottom


{-| X uses a log10 scale fixed to 10 .. 2,000,000 (10 fits the smallest
Arab–Israeli sub-conflict). -}
xMinLog : Float
xMinLog =
    1.0


xMaxLog : Float
xMaxLog =
    6.3


xScale : Int -> Float
xScale killed =
    let
        l =
            logBase 10 (toFloat (max 1 killed))

        t =
            (l - xMinLog) / (xMaxLog - xMinLog)
    in
    margin.left + t * plotW


yMax : Bool -> Dict.Dict String String -> Chamber -> Scope -> Bool -> List Conflict -> Float
yMax collapse series chamber scope includeAlt conflicts =
    conflicts
        |> List.filter (not << isCategory)
        |> List.map (metricValue collapse series chamber scope includeAlt >> toFloat)
        |> List.maximum
        |> Maybe.withDefault 1
        |> (\m -> Basics.max 1 (m * 1.08))


yScale : Float -> Int -> Float
yScale top condemnations =
    margin.top + plotH - (toFloat condemnations / top) * plotH


chart : List Conflict -> UIState -> Svg Msg
chart conflicts ui =
    let
        top =
            yMax ui.collapse ui.series ui.chamber ui.scope ui.includeAlt conflicts
    in
    svg
        [ S.viewBox ("0 0 " ++ String.fromFloat width ++ " " ++ String.fromFloat height)
        , S.width "100%"
        , A.style "max-width" (String.fromFloat width ++ "px")
        , A.style "border" "1px solid #eee"
        ]
        (axes ui.chamber top
            ++ List.map (dot ui top) conflicts
            ++ hoverLabel ui top ui.hover.conflict
        )


axes : Chamber -> Float -> List (Svg Msg)
axes chamber top =
    let
        xticks =
            [ 1, 2, 3, 4, 5, 6 ]
                |> List.map
                    (\e ->
                        let
                            v =
                                10 ^ e

                            x =
                                xScale v
                        in
                        g []
                            [ line [ S.x1 (f x), S.y1 (f margin.top), S.x2 (f x), S.y2 (f (margin.top + plotH)), S.stroke "#f0f0f0" ] []
                            , axisText x (margin.top + plotH + 20) "middle" (formatInt v)
                            ]
                    )

        ystep =
            tickStep top

        yticks =
            List.range 0 (ceiling (top / ystep))
                |> List.map
                    (\i ->
                        let
                            v =
                                toFloat i * ystep

                            y =
                                yScale top (round v)
                        in
                        g []
                            [ line [ S.x1 (f margin.left), S.y1 (f y), S.x2 (f (margin.left + plotW)), S.y2 (f y), S.stroke "#f0f0f0" ] []
                            , axisText (margin.left - 12) (y + 4) "end" (String.fromInt (round v))
                            ]
                    )
    in
    xticks
        ++ yticks
        ++ [ line [ S.x1 (f margin.left), S.y1 (f (margin.top + plotH)), S.x2 (f (margin.left + plotW)), S.y2 (f (margin.top + plotH)), S.stroke "#999" ] []
           , line [ S.x1 (f margin.left), S.y1 (f margin.top), S.x2 (f margin.left), S.y2 (f (margin.top + plotH)), S.stroke "#999" ] []
           , axisText (margin.left + plotW / 2) (height - 8) "middle" "People killed (cumulative, log scale)"
           , Svg.text_
                [ S.x (f 18), S.y (f (margin.top + plotH / 2)), S.textAnchor "middle", S.fontSize "13", S.fill "#333", S.transform ("rotate(-90 18 " ++ f (margin.top + plotH / 2) ++ ")") ]
                [ Svg.text (chamberLabel chamber ++ " condemnations") ]
           ]


dot : UIState -> Float -> Conflict -> Svg Msg
dot ui top c =
    let
        selectionActive =
            not (Set.isEmpty ui.selected) || not (Set.isEmpty ui.countries)

        isHoverCountry =
            ui.hover.country == Just c.country

        shown =
            Set.member c.name ui.selected || Set.member c.country ui.countries || isHoverCountry

        emphasized =
            shown

        opacity =
            if selectionActive then
                if shown then
                    "0.95"

                else
                    "0.12"

            else
                case ui.hover.country of
                    Nothing ->
                        "0.8"

                    Just _ ->
                        if isHoverCountry then
                            "0.95"

                        else
                            "0.12"

        value =
            metricValue ui.collapse ui.series ui.chamber ui.scope ui.includeAlt c

        category =
            isCategory c

        cx =
            if category then
                margin.left + 6

            else
                xScale c.killed

        cy =
            if category then
                Basics.max margin.top (yScale top value)

            else
                yScale top value

        marker =
            circle
                [ S.cx (f cx)
                , S.cy (f cy)
                , S.r
                    (if emphasized then
                        "7"

                     else
                        "5"
                    )
                , S.fill
                    (if category then
                        "#888"

                     else
                        colorFor c.country
                    )
                , S.fillOpacity opacity
                , S.stroke
                    (if emphasized then
                        "#222"

                     else
                        "#fff"
                    )
                , S.strokeWidth
                    (if emphasized then
                        "2"

                     else
                        "1"
                    )
                , A.style "cursor" "pointer"
                , onMouseOver (HoverConflict (Just c))
                , onMouseOut (HoverConflict Nothing)
                , onClick (ToggleSelect c)
                ]
                [ Svg.title []
                    [ Svg.text
                        (if category then
                            c.name ++ " — " ++ String.fromInt value ++ " condemnations (no death toll on this chart)"

                         else
                            c.name ++ " (" ++ c.country ++ ") — " ++ formatInt c.killed ++ " killed, " ++ String.fromInt value ++ " condemnations"
                        )
                    ]
                ]
    in
    if category then
        g []
            [ marker
            , Svg.text_ [ S.x (f (cx + 11)), S.y (f (cy + 4)), S.fontSize "11", S.fill "#666" ]
                [ Svg.text ("Other: " ++ String.fromInt value) ]
            ]

    else
        marker


hoverLabel : UIState -> Float -> Maybe Conflict -> List (Svg Msg)
hoverLabel ui top hovered =
    case hovered of
        Nothing ->
            []

        Just c ->
            let
                x =
                    if isCategory c then
                        margin.left + 6

                    else
                        xScale c.killed

                y =
                    Basics.max margin.top (yScale top (metricValue ui.collapse ui.series ui.chamber ui.scope ui.includeAlt c))

                anchor =
                    if x > margin.left + plotW * 0.6 then
                        "end"

                    else
                        "start"

                dx =
                    if anchor == "end" then
                        -10

                    else
                        10
            in
            [ Svg.text_
                [ S.x (f (x + dx)), S.y (f (y - 10)), S.textAnchor anchor, S.fontSize "13", S.fontWeight "600", S.fill "#222" ]
                [ Svg.text (c.name ++ " (" ++ c.country ++ ")") ]
            ]



-- SELECTION PANEL


selectionPanel : List Conflict -> UIState -> Html Msg
selectionPanel conflicts ui =
    let
        selected =
            List.filter (\c -> Set.member c.name ui.selected) conflicts
    in
    if List.isEmpty selected then
        p [ A.style "color" "#888", A.style "font-size" "0.85rem", A.style "margin" "0.6rem 0" ]
            [ text "Tip: click dots to select them (multiple) and dim the rest. The selection is saved in the page URL — copy it to share." ]

    else
        div
            [ A.style "margin" "0.6rem 0"
            , A.style "padding" "0.6rem 0.8rem"
            , A.style "border" "1px solid #d0ebff"
            , A.style "background" "#f1f9ff"
            , A.style "border-radius" "8px"
            , A.style "font-size" "0.9rem"
            ]
            (div [ A.style "display" "flex", A.style "justify-content" "space-between", A.style "margin-bottom" "0.3rem" ]
                [ span [ A.style "font-weight" "600" ] [ text (String.fromInt (List.length selected) ++ " selected") ]
                , span [ HE.onClick ClearSelection, A.style "cursor" "pointer", A.style "color" "#1c7ed6" ] [ text "clear all" ]
                ]
                :: List.map (selectionRow ui) selected
            )


selectionRow : UIState -> Conflict -> Html Msg
selectionRow ui c =
    let
        res =
            resolutions ui.chamber ui.scope ui.includeAlt c

        isExpanded =
            Set.member c.name ui.expanded
    in
    div [ A.style "padding" "0.3rem 0", A.style "border-top" "1px solid #e3f0fb" ]
        [ div []
            [ span [ HE.onClick (RemoveSelect c.name), A.style "cursor" "pointer", A.style "color" "#999", A.style "margin-right" "8px" ] [ text "✕" ]
            , span [ A.style "font-weight" "600" ] [ text c.name ]
            , span [ A.style "color" "#666" ]
                [ text ("  ·  " ++ c.country ++ "  ·  " ++ formatInt c.killed ++ " killed  ·  ") ]
            , sourceLink c.deathsUrl "deaths ↗"
            , text "  ·  "
            , span
                [ HE.onClick (ToggleExpand c.name)
                , A.style "cursor" "pointer"
                , A.style "color" "#1c7ed6"
                ]
                [ text
                    ((if List.isEmpty res then
                        "▸ "

                      else if isExpanded then
                        "▾ "

                      else
                        "▸ "
                     )
                        ++ String.fromInt (List.length res)
                        ++ " "
                        ++ chamberLabel ui.chamber
                        ++ " condemnations"
                    )
                ]
            ]
        , if isExpanded && not (List.isEmpty res) then
            div [ A.style "margin" "0.2rem 0 0.3rem 1.4rem", A.style "font-size" "0.85rem" ]
                (List.map resolutionItem (List.take 80 res)
                    ++ (if List.length res > 80 then
                            [ div [ A.style "color" "#888", A.style "padding" "2px 0" ]
                                [ text ("… and " ++ String.fromInt (List.length res - 80) ++ " more") ]
                            ]

                        else
                            []
                       )
                )

          else
            text ""
        ]


resolutionItem : ( String, String ) -> Html Msg
resolutionItem ( prefix, symbol ) =
    div [ A.style "padding" "1px 0" ]
        [ span [ A.style "color" "#888" ] [ text prefix ]
        , a [ A.href (docUrl symbol), A.target "_blank", A.rel "noopener" ] [ text symbol ]
        ]


{-| Link to the resolution on the UN's document site, e.g.
S/RES/2334(2016) -> https://docs.un.org/en/S/RES/2334(2016). Commission on Human
Rights resolutions (E/CN.4/RES/<year>/<num>) live on OHCHR as Word docs. -}
docUrl : String -> String
docUrl symbol =
    case String.split "/" symbol of
        [ "E", "CN.4", "RES", year, num ] ->
            "https://ap.ohchr.org/documents/E/CHR/resolutions/E-CN_4-RES-" ++ year ++ "-" ++ num ++ ".doc"

        _ ->
            "https://docs.un.org/en/" ++ String.replace " " "%20" symbol


sourceLink : String -> String -> Html Msg
sourceLink url label =
    a [ A.href url, A.target "_blank", A.rel "noopener" ] [ text label ]



-- COUNTRY LIST


countryList : List Conflict -> UIState -> Html Msg
countryList conflicts ui =
    let
        counts =
            conflicts
                |> List.filter (not << isCategory)
                |> List.foldl
                    (\c -> Dict.update c.country (\m -> Just (1 + Maybe.withDefault 0 m)))
                    Dict.empty
                |> Dict.toList
    in
    div [ A.style "margin" "0.75rem 0" ]
        [ p [ A.style "color" "#555", A.style "font-size" "0.85rem", A.style "margin" "0 0 0.4rem" ]
            [ text "Countries (hover to highlight, click to keep highlighted):" ]
        , div [ A.style "display" "flex", A.style "flex-wrap" "wrap", A.style "gap" "6px" ]
            (List.map (countryChip ui) counts)
        ]


countryChip : UIState -> ( String, Int ) -> Html Msg
countryChip ui ( country, _ ) =
    let
        sticky =
            Set.member country ui.countries

        active =
            sticky || ui.hover.country == Just country
    in
    div
        [ HE.onMouseEnter (HoverCountry (Just country))
        , HE.onMouseLeave (HoverCountry Nothing)
        , HE.onClick (ToggleCountry country)
        , A.style "display" "inline-flex"
        , A.style "align-items" "center"
        , A.style "gap" "5px"
        , A.style "padding" "2px 9px"
        , A.style "border-radius" "12px"
        , A.style "font-size" "0.8rem"
        , A.style "cursor" "pointer"
        , A.style "border"
            (if sticky then
                "1px solid #1c7ed6"

             else
                "1px solid #e2e2e2"
            )
        , A.style "background"
            (if active then
                "#e7f5ff"

             else
                "#fff"
            )
        ]
        [ span
            [ A.style "width" "10px"
            , A.style "height" "10px"
            , A.style "border-radius" "50%"
            , A.style "background" (colorFor country)
            ]
            []
        , text country
        ]


{-| The "Other" bucket as its own selectable chip on a separate line — its
condemnations don't target a charted country, so it sits apart from the country
list. Clicking it selects the Other category so the panel lists its resolutions. -}
otherChip : UIState -> Data -> Html Msg
otherChip ui data =
    let
        cat =
            otherCategory data

        n =
            metricValue ui.collapse ui.series ui.chamber ui.scope ui.includeAlt cat

        active =
            Set.member cat.name ui.selected
    in
    div [ A.style "margin" "0.1rem 0 0.75rem" ]
        [ span [ A.style "color" "#555", A.style "font-size" "0.85rem", A.style "margin-right" "6px" ] [ text "Not a charted country:" ]
        , span
            [ HE.onClick (ToggleSelect cat)
            , A.style "display" "inline-flex"
            , A.style "align-items" "center"
            , A.style "gap" "5px"
            , A.style "padding" "2px 9px"
            , A.style "border-radius" "12px"
            , A.style "font-size" "0.8rem"
            , A.style "cursor" "pointer"
            , A.style "border"
                (if active then
                    "1px solid #1c7ed6"

                 else
                    "1px solid #e2e2e2"
                )
            , A.style "background"
                (if active then
                    "#e7f5ff"

                 else
                    "#fff"
                )
            ]
            [ span [ A.style "width" "10px", A.style "height" "10px", A.style "border-radius" "50%", A.style "background" "#888" ] []
            , text ("Other — condemns a non-charted state, a non-state actor, or no specific party (" ++ String.fromInt n ++ ")")
            ]
        ]



-- HELPERS


{-| Stable, distinct-ish colour per country: hash the name to an HSL hue.
Avoids maintaining a fixed palette for the ~40 countries in the data. -}
colorFor : String -> String
colorFor country =
    "hsl(" ++ String.fromInt (hueOf country) ++ ", 65%, 48%)"


hueOf : String -> Int
hueOf country =
    String.foldl (\ch acc -> modBy 360 (acc * 31 + Char.toCode ch)) 7 country


f : Float -> String
f =
    String.fromFloat


axisText : Float -> Float -> String -> String -> Svg msg
axisText x y anchor label =
    Svg.text_ [ S.x (f x), S.y (f y), S.textAnchor anchor, S.fontSize "12", S.fill "#555" ] [ Svg.text label ]


tickStep : Float -> Float
tickStep top =
    if top > 200 then
        50

    else if top > 80 then
        20

    else if top > 30 then
        10

    else if top > 12 then
        5

    else
        2


formatInt : Int -> String
formatInt n =
    if n >= 1000000 then
        String.fromInt (n // 1000000) ++ "M"

    else if n >= 1000 then
        String.fromInt (n // 1000) ++ "K"

    else
        String.fromInt n



-- MAIN


main : Program () Model Msg
main =
    Browser.application
        { init = init
        , view = view
        , update = update
        , subscriptions = \_ -> Sub.none
        , onUrlRequest = LinkClicked
        , onUrlChange = UrlChanged
        }
