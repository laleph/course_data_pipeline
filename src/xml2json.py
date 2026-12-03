import argparse
import json
import os
import re
import sys
from typing import List

import bleach
import xmltodict
from markdownify import markdownify

# Add src directory to sys.path to allow imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from HISCourse import HISCourse


def remove_duplicate_entries(kreativeu_data_dict):
    """Remove duplicate entries from the SOAP response and update the XML dictionary"""
    # get courses data from xml_dict
    courses_list = kreativeu_data_dict.get("KreativEU", {}).get("veranstaltung", [])

    # remove duplicate entries
    # TODO check with Daniel to remove this from the original xml
    for course in courses_list:
        if isinstance(course.get("kommentar"), list):
            course["kommentar"] = course["kommentar"][0]
        if isinstance(course.get("literatur"), list):
            course["literatur"] = course["literatur"][0]
        if isinstance(course.get("moodle"), list):
            course["moodle"] = course["moodle"][0]

    # Update the original xml_dict with modified courses_data
    if "KreativEU" in kreativeu_data_dict:
        kreativeu_data_dict["KreativEU"]["veranstaltung"] = courses_list
    else:
        print("Error: 'KreativEU' key not found in XML dictionary.")
        return None
    return kreativeu_data_dict


def remove_tests(kreativeu_data_dict):
    """Remove Test and Examination entries from the SOAP response and update the XML dictionary"""
    # get courses data from xml_dict
    courses_list = kreativeu_data_dict.get("KreativEU", {}).get("veranstaltung", [])

    # Create a new list without tests and examinations to avoid modifying list during iteration
    filtered_courses = [course for course in courses_list if course.get("typ") not in ["Test", "Examination"]]

    # Update the original xml_dict with modified courses_data
    if "KreativEU" in kreativeu_data_dict:
        kreativeu_data_dict["KreativEU"]["veranstaltung"] = filtered_courses
    else:
        print("Error: 'KreativEU' key not found, remove 'Test' and 'Examination' entries failed.")
        return None
    return kreativeu_data_dict


def sanitize_and_convert(value):
    """convert (and sanitize) HTML values to Markdown"""
    if isinstance(value, str):
        # Sanitize HTML using bleach
        sanitized_html = bleach.clean(
            value,
            tags=["b", "i", "u", "a", "p", "strong", "em", "ul", "ol", "li"],
            attributes={"a": ["href", "title"], "p": [], "strong": [], "em": []},
            protocols=["http", "https"],
        )

        # Convert sanitized HTML to Markdown
        markdown_value = markdownify(sanitized_html)

        # Replace <u> tags with **bold**
        markdown_value = re.sub(
            r"<span style=\"text-decoration: underline;\">(.*?)</span>",
            r"<u>\1</u>",
            markdown_value,
        )

        # Convert HTML headers to Markdown headers using regex
        markdown_value = re.sub(
            r"<h([1-6])>(.*?)<\/h\1>",
            lambda m: "#" * int(m.group(1)) + " " + m.group(2),
            markdown_value,
        )

        return markdown_value
    return value


def recursive_conversion(keu_dict):
    """apply HTML to markdown conversion to all string values in xml_dict recursively"""
    if isinstance(keu_dict, dict):
        return {k: (recursive_conversion(v) if k != "moodle" else v) for k, v in keu_dict.items()}
    elif isinstance(keu_dict, list):
        return [recursive_conversion(i) for i in keu_dict]
    else:
        return sanitize_and_convert(keu_dict)


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert the HIS SOAP XML response to JSON.")
    parser.add_argument(
        "--xml-file",
        default="data/input/SOAP_response.xml",
        help="Path to the XML data input file (default: data/input/SOAP_response.xml)",
    )
    parser.add_argument(
        "--json-output",
        default="output/intermediate.json",
        help="Path to the intermediate JSON output file (default: output/intermediate.json)",
    )
    args = parser.parse_args()

    with open(args.xml_file, encoding="utf-8") as f:
        xml_dict = xmltodict.parse(f.read())

    xml_dict = remove_tests(xml_dict)
    if xml_dict is None:
        return 1
    xml_dict = remove_duplicate_entries(xml_dict)
    if xml_dict is None:
        print("Failed to remove duplicate entries.")
        return 1
    # html to markdown for all strings in the dictionary
    xml_dict = recursive_conversion(xml_dict)

    os.makedirs(os.path.dirname(args.json_output) or ".", exist_ok=True)
    with open(args.json_output, "w", encoding="utf-8") as f:
        json.dump(xml_dict, f, indent=2)

    # Check SOAP data according to HISCourse definition
    courses_data = xml_dict["KreativEU"].get("veranstaltung", [])
    his_courses: List[HISCourse] = [HISCourse(**course) for course in courses_data]

    # Output course and lecturer to console for debugging purposes
    for hcourse in his_courses:
        print(f"Course Title: {hcourse.titel}, Type: {hcourse.typ}")
        lecturers = hcourse.lehrperson if isinstance(hcourse.lehrperson, list) else [hcourse.lehrperson]
        for lp in filter(None, lecturers):
            print(f"  Lecturer: {lp.Vorname} {lp.Nachname}")
    print(f"Wrote {len(his_courses)} courses to {args.json_output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
