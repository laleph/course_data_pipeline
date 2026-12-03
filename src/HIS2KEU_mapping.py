"""HIS2KEU Course Mapping

This module provides utilities to transform data from HIS to the KreativEU (KEU) Course format.
It includes functions for:
- Date/time parsing from HIS-specific formats
- Type mapping between HIS and KEUCourse enums
- Custom JSON serialization for pydantic HttpUrl objects
- Data transformation and validation

The module relies on:
- `pydantic` for data validation and model handling
- `HISCourse` and `KEUCourse` data models from respective modules

Usage:
- Run as a script to process a JSON file and output KEUCourse data
- Import functions like `map_his_to_keu` for programmatic data transformation
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from typing import Dict, List, Optional, TypeVar, Union
from zoneinfo import ZoneInfo

from pydantic import HttpUrl

# Add src directory to sys.path to allow imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from HISCourse import CourseCycle as HISCourseCycle
from HISCourse import HISCourse, RootResponse
from HISCourse import Typ as HISCourseTyp
from KreativEU import CourseCycle as KEUCourseCycle
from KreativEU import (
    KEUCourse,
    Language,
    Modus,
    Semester,
    StudyProgramme,
    Term,
    TypeOfCourse,
    University,
)

_DEFAULT_HIS_CATALOGUE_URL = HttpUrl(
    "https://his.uni-greifswald.de/qisserver/rds?state=change&type=5&moduleParameter=veranstaltungSearch&nextdir=change&next=search.vm&subdir=veranstaltung&_form=display&function=search&clean=y&category=veranstaltung.search&navigationPosition=lectures%2Csearch&breadcrumb=searchLectures&topitem=lectures&subitem=search&noDBAction=y&init=y"
)

T = TypeVar("T")  # Define T as a TypeVar

# HIS dates/times are local Greifswald time; converting explicitly keeps the
# output independent of the timezone of the machine running the pipeline.
HIS_TIMEZONE = ZoneInfo("Europe/Berlin")

PLACEHOLDER_COURSE_CONTENT = "Detailed course content to be provided."


def custom_json_encoder(o):
    """Custom JSON encoder to handle pydantic HttpUrl and datetime objects."""
    if isinstance(o, HttpUrl):
        return str(o)
    elif isinstance(o, datetime):
        return o.isoformat()
    return json.JSONEncoder().default(o)


def get_first_item(data_obj: Optional[Union[List[T], T]]) -> Optional[T]:
    """Helper function to get the first item if data is a list,
    or data itself if it's a single item."""
    if isinstance(data_obj, list):
        return data_obj[0] if data_obj else None
    return data_obj


def as_list(data_obj: Optional[Union[List[T], T]]) -> List[T]:
    """Normalise HIS's "single item or list" fields to a list (None -> [])."""
    if data_obj is None:
        return []
    return data_obj if isinstance(data_obj, list) else [data_obj]


TYPE_OF_COURSE_MAPPING: Dict[HISCourseTyp, TypeOfCourse] = {
    HISCourseTyp.Practical: TypeOfCourse.Practical,
    HISCourseTyp.Archive_Seminar: TypeOfCourse.Seminar,
    HISCourseTyp.Colloquium: TypeOfCourse.Lecture,
    HISCourseTyp.Seminar: TypeOfCourse.Seminar,
    HISCourseTyp.Introductory_Seminar: TypeOfCourse.Seminar,
    HISCourseTyp.Seminar_Lecture: TypeOfCourse.Lecture,  # Prioritizing Lecture
    HISCourseTyp.Excursion: TypeOfCourse.Excursion,
    HISCourseTyp.Course: TypeOfCourse.Lecture,  # General term, mapping to Lecture
    HISCourseTyp.Foundation_Course: TypeOfCourse.Lecture,
    HISCourseTyp.Block_Seminar: TypeOfCourse.Seminar,
    HISCourseTyp.Test: TypeOfCourse.Other,  # Assessment, not a course type
    HISCourseTyp.Lecture: TypeOfCourse.Lecture,
    HISCourseTyp.Advanced_Seminar: TypeOfCourse.Seminar,
    HISCourseTyp.Senior_Seminar: TypeOfCourse.Seminar,
    HISCourseTyp.Examination: TypeOfCourse.Other,  # Assessment
    HISCourseTyp.Artistic_Training: TypeOfCourse.Practical,
    HISCourseTyp.Practice: TypeOfCourse.Practical,
    HISCourseTyp.Seminar_Practical: TypeOfCourse.Seminar,  # Prioritizing Seminar
    HISCourseTyp.Lecture_Practical_Course: TypeOfCourse.Practical,
    HISCourseTyp.Practical_Course: TypeOfCourse.Practical,
    HISCourseTyp.Project: TypeOfCourse.Project,
}

COURSE_CYCLE_MAP = {
    HISCourseCycle.Block: KEUCourseCycle.Block,
    HISCourseCycle.Block_Sa: KEUCourseCycle.Block,
    HISCourseCycle.Singular: KEUCourseCycle.SingleEvent,
    HISCourseCycle.a14day: KEUCourseCycle.BiWeekly,
    HISCourseCycle.n_V: KEUCourseCycle.Flexible,
    HISCourseCycle.Monthly: KEUCourseCycle.Monthly,
    HISCourseCycle.Block_SaSo: KEUCourseCycle.Block,
    HISCourseCycle.BlockSaSo: KEUCourseCycle.Block,
    HISCourseCycle.Weekly: KEUCourseCycle.Weekly,
}

# TODO necessary? derive weekday from iso format?
DAY_MAP_HIS_TO_VERBOSE = {
    "Mo": "Mondays",
    "Di": "Tuesdays",
    "Mi": "Wednesdays",
    "Do": "Thursdays",
    "Fr": "Fridays",
    "Sa": "Saturdays",
    "So": "Sundays",
}


def parse_his_datetime(date_str: Optional[str], time_str: Optional[str] = None) -> Optional[datetime]:
    """Parses HIS date (DD.MM.YYYY) and optional time (HH:MM) strings, given in
    Europe/Berlin local time, into a UTC datetime. Returns None if parsing fails."""
    if not date_str:
        return None
    try:
        if time_str:
            naive = datetime.strptime(f"{date_str} {time_str}", "%d.%m.%Y %H:%M")
        else:
            naive = datetime.strptime(date_str, "%d.%m.%Y")  # time defaults to 00:00
    except ValueError:
        return None
    return naive.replace(tzinfo=HIS_TIMEZONE).astimezone(timezone.utc)


def assigned_contact_name(his_course: HISCourse) -> str:
    """Full name of the first listed lecturer, or a placeholder."""
    lehrperson = get_first_item(his_course.lehrperson)  # TODO only first contact? correct
    if lehrperson:
        parts = [p for p in (lehrperson.Vorname, lehrperson.Nachname) if p]
        if parts:
            return " ".join(parts)
    return "N/A (Staff)"


def department_or_field_of_study(his_course: HISCourse) -> str:
    """Study programme name, falling back to the institution, then a placeholder."""
    studiengang = get_first_item(his_course.studiengang)
    if studiengang and studiengang.Studiengang:
        return studiengang.Studiengang
    einrichtung = get_first_item(his_course.einrichtung)
    if einrichtung and einrichtung.Einrichtung:
        return einrichtung.Einrichtung
    return "N/A (Department)"


def study_programmes(his_course: HISCourse) -> List[StudyProgramme]:
    """Derive the study programme from the first Studiengang; default to all levels."""
    studiengang = get_first_item(his_course.studiengang)
    if studiengang and studiengang.Studiengang:
        sg_lower = studiengang.Studiengang.lower()
        if "bachelor" in sg_lower:
            return [StudyProgramme.Bachelor]
        if "master" in sg_lower:
            return [StudyProgramme.Master]
        if "phd" in sg_lower or "doktor" in sg_lower:
            return [StudyProgramme.PhD]
    return [StudyProgramme.Bachelor, StudyProgramme.Master, StudyProgramme.PhD]


def type_of_course(his_course: HISCourse) -> TypeOfCourse:
    """Map the HIS course type to a KEU TypeOfCourse (Other if unknown)."""
    result = TYPE_OF_COURSE_MAPPING.get(his_course.typ)
    if result is None:
        # Fallback lookup by value string, in case an equal-valued enum from another module is used
        result = next(
            (v for k, v in TYPE_OF_COURSE_MAPPING.items() if k.value == his_course.typ.value),
            TypeOfCourse.Other,
        )
    return result


def build_term(his_course: HISCourse) -> Optional[Term]:
    """Build the KEU Term (appointments + semester) from HIS Termin entries and semid."""
    term_data = {}

    appointments = []
    for t in as_list(his_course.termin):
        s_dt = parse_his_datetime(t.startdat, t.start)
        e_dt = parse_his_datetime(t.enddat, t.end)
        appointments.append(
            {
                "courseCycle": COURSE_CYCLE_MAP[t.type],
                # time of the appointment as datetime in order to derive weekdays in UTC
                "start": s_dt,
                "end": e_dt,
                # dates for the start and end of the series, e.g., for weekly this usually
                # means the first and last day of the lecture series in UTC, so that the
                # CC app can use it for scheduling
                "startDate": s_dt,
                "endDate": e_dt,
            }
        )
    if appointments:
        term_data["appointments"] = appointments

    if his_course.semid:
        sem_lower = his_course.semid.lower()
        if "wise" in sem_lower or "winter" in sem_lower:
            term_data["semester"] = Semester.Autumn_Winter
        elif "sose" in sem_lower or "summer" in sem_lower:
            term_data["semester"] = Semester.Spring_Summer

    return Term(**term_data) if term_data else None


def combine_course_content(his_course: HISCourse) -> str:
    """Combine the main content with the additional sections found in HIS.
    Returns an empty string if HIS provides no content at all."""
    sections = [his_course.lerninhalt] if his_course.lerninhalt else []
    for heading, text in (
        ("Assessment", his_course.nachweis),
        ("Comments", his_course.kommentar),
        # Bemerkung and Kommentar are similar in meaning; this may be redundant.
        ("Remarks", his_course.bemerkung),
        ("Access Requirements", his_course.zugang),
    ):
        if text:
            sections.append(f"\n## **{heading}**\n{text}")
    return "\n\n".join(sections).strip()


def collect_emails(his_course: HISCourse) -> List[str]:
    """Email addresses of all persons listed in the course appointments (Termine)."""
    return [
        person.EMail
        for termin in as_list(his_course.termin)
        for person in as_list(termin.person)
        if person and person.EMail
    ]


def moodle_urls(his_course: HISCourse) -> List[HttpUrl]:
    """Moodle link(s) of the course."""
    return [HttpUrl(str(url)) for url in as_list(his_course.moodle)]


def catalogue_urls(his_course: HISCourse) -> List[HttpUrl]:
    """Moodle link(s), falling back to the general HIS catalogue link."""
    return moodle_urls(his_course) or [_DEFAULT_HIS_CATALOGUE_URL]


def map_his_to_keu(
    his_course: HISCourse,
    university: University,
    default_language: Language = Language.English,
    default_modus: Modus = Modus.Inperson,
) -> KEUCourse:
    """Maps a HISCourse object to a KreativEU KEUCourse object."""
    # TODO only add compulsory items and leave voluntary elements if empty
    keu_course_data = {
        "assignedContact": assigned_contact_name(his_course),
        "courseContent": combine_course_content(his_course) or PLACEHOLDER_COURSE_CONTENT,
        "courseName": his_course.titel,
        "departmentOrFieldOfStudy": department_or_field_of_study(his_course),
        "ectsCredits": None,
        "learningOutcomes": his_course.zielgruppe,
        "linkToLocalWebsiteOrCatalogue": catalogue_urls(his_course),  # TODO add detailed link to Catalogue
        "localCourseCode": his_course.id,
        "modus": default_modus,  # TODO check again if there is a corresponding HIS data element
        # SWS means weekly hours; KEU requires >= 1, so 0 means "unknown"
        "studentsWorkload": his_course.sws if his_course.sws else None,
        "studyProgramme": study_programmes(his_course),
        "typeOfCourse": [type_of_course(his_course)],
        "university": [university],  # TODO check whether many universities possible in HIS?!
        "language": [default_language],
        "literatureAndCourseMaterials": his_course.literatur,
        "maxParticipants": (
            his_course.maxTeilnehmer if his_course.maxTeilnehmer is not None and his_course.maxTeilnehmer > 0 else None
        ),
        "minParticipants": 1,  # Default from KEUCourse model, HIS doesn't provide this
        "term": build_term(his_course),
        "email": collect_emails(his_course),
        "keywords": None,  # TODO generate keywords from content, etc. with AI
        "kreativeuMicroCredentials": None,  # not yet existing at UG
        "languageLevel": None,  # first English only, for future (non-)English courses
        "LMS": moodle_urls(his_course),
    }
    return KEUCourse(**keu_course_data)


def map_courses(his_courses: List[HISCourse], university: University) -> List[KEUCourse]:
    """Map all HIS courses, skipping those of type Other (tests/exams) and logging failures."""
    keu_courses = []
    for n, course in enumerate(his_courses, start=1):
        print(f"--- Processing HIS Course {n}: {course.titel} ({course.id})")
        try:
            mapped = map_his_to_keu(course, university=university)
        except Exception as e:
            print(f"An error occurred during mapping course '{course.titel}': {e}")
            print("HISCourse data:", course.model_dump_json(indent=2))
            continue
        # typeOfCourse is a list of enum values (use_enum_values=True)
        if TypeOfCourse.Other.value in mapped.typeOfCourse:
            print("Skipped (type Other).")
            continue
        keu_courses.append(mapped)
        print(mapped.model_dump_json(indent=2))
        print("-" * 40 + "\n")
    return keu_courses


def main() -> int:
    parser = argparse.ArgumentParser(description="Map a JSON file with course catalogue data to the KEU format.")
    parser.add_argument(
        "--json-input",
        default="output/intermediate.json",
        help="Path to the JSON data input file (default: output/intermediate.json)",
    )
    parser.add_argument(
        "--json-output",
        default="output/UG_keu_courses.json",
        help="Path to the KEU JSON data output file (default: output/UG_keu_courses.json)",
    )
    args = parser.parse_args()

    try:
        with open(args.json_input, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        print(f"Error: {args.json_input} not found. Please create it with xml2json.py.")
        return 1
    except json.JSONDecodeError as e:
        print(f"Error: Could not decode JSON from {args.json_input}: {e}")
        return 1

    his_courses = RootResponse.model_validate(data).KreativEU.veranstaltung
    print(f"Found {len(his_courses)} HIS courses. Mapping to KEUCourse format...\n")
    keu_courses = map_courses(his_courses, University.UG)
    print(f"Mapped {len(keu_courses)} of {len(his_courses)} courses.")

    # Only written after a successful load, so a failed run never clobbers a good output file.
    os.makedirs(os.path.dirname(args.json_output) or ".", exist_ok=True)
    with open(args.json_output, "w", encoding="utf-8") as f:
        json.dump(
            [course.model_dump() for course in keu_courses],
            f,
            indent=2,
            default=custom_json_encoder,  # HttpUrl and datetime are not JSON serialisable
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
