"""Canadian post-secondary institutions seed."""

CANADIAN_INSTITUTIONS = [
    # Ontario
    ("University of Toronto", "ON", "University"),
    ("York University", "ON", "University"),
    ("Toronto Metropolitan University", "ON", "University"),
    ("McMaster University", "ON", "University"),
    ("University of Waterloo", "ON", "University"),
    ("Western University", "ON", "University"),
    ("Queen's University", "ON", "University"),
    ("Carleton University", "ON", "University"),
    ("University of Ottawa", "ON", "University"),
    ("University of Guelph", "ON", "University"),
    ("Wilfrid Laurier University", "ON", "University"),
    ("Brock University", "ON", "University"),
    ("Trent University", "ON", "University"),
    ("Lakehead University", "ON", "University"),
    ("Laurentian University", "ON", "University"),
    ("OCAD University", "ON", "University"),
    ("Nipissing University", "ON", "University"),
    ("Ontario Tech University", "ON", "University"),
    ("Algonquin College", "ON", "College"),
    ("Seneca Polytechnic", "ON", "College"),
    ("Humber College", "ON", "College"),
    ("Centennial College", "ON", "College"),
    ("George Brown College", "ON", "College"),
    ("Sheridan College", "ON", "College"),
    ("Fanshawe College", "ON", "College"),
    ("Conestoga College", "ON", "College"),
    ("Mohawk College", "ON", "College"),
    ("Durham College", "ON", "College"),

    # Quebec
    ("McGill University", "QC", "University"),
    ("Université de Montréal", "QC", "University"),
    ("Concordia University", "QC", "University"),
    ("Université Laval", "QC", "University"),
    ("Université de Sherbrooke", "QC", "University"),
    ("Université du Québec à Montréal", "QC", "University"),
    ("HEC Montréal", "QC", "University"),
    ("Bishop's University", "QC", "University"),
    ("Polytechnique Montréal", "QC", "University"),
    ("Dawson College", "QC", "College"),
    ("Vanier College", "QC", "College"),
    ("John Abbott College", "QC", "College"),

    # British Columbia
    ("University of British Columbia", "BC", "University"),
    ("Simon Fraser University", "BC", "University"),
    ("University of Victoria", "BC", "University"),
    ("University of Northern British Columbia", "BC", "University"),
    ("Thompson Rivers University", "BC", "University"),
    ("Kwantlen Polytechnic University", "BC", "University"),
    ("Emily Carr University of Art + Design", "BC", "University"),
    ("Capilano University", "BC", "University"),
    ("Vancouver Community College", "BC", "College"),
    ("British Columbia Institute of Technology", "BC", "Polytechnic"),
    ("Douglas College", "BC", "College"),
    ("Langara College", "BC", "College"),
    ("Camosun College", "BC", "College"),

    # Alberta
    ("University of Alberta", "AB", "University"),
    ("University of Calgary", "AB", "University"),
    ("University of Lethbridge", "AB", "University"),
    ("Mount Royal University", "AB", "University"),
    ("MacEwan University", "AB", "University"),
    ("Athabasca University", "AB", "University"),
    ("Southern Alberta Institute of Technology", "AB", "Polytechnic"),
    ("Northern Alberta Institute of Technology", "AB", "Polytechnic"),
    ("Bow Valley College", "AB", "College"),

    # Manitoba
    ("University of Manitoba", "MB", "University"),
    ("University of Winnipeg", "MB", "University"),
    ("Brandon University", "MB", "University"),
    ("Red River College Polytechnic", "MB", "Polytechnic"),

    # Saskatchewan
    ("University of Saskatchewan", "SK", "University"),
    ("University of Regina", "SK", "University"),
    ("Saskatchewan Polytechnic", "SK", "Polytechnic"),

    # Nova Scotia
    ("Dalhousie University", "NS", "University"),
    ("Saint Mary's University", "NS", "University"),
    ("Mount Saint Vincent University", "NS", "University"),
    ("Acadia University", "NS", "University"),
    ("St. Francis Xavier University", "NS", "University"),
    ("Cape Breton University", "NS", "University"),
    ("NSCAD University", "NS", "University"),
    ("Nova Scotia Community College", "NS", "College"),

    # New Brunswick
    ("University of New Brunswick", "NB", "University"),
    ("Mount Allison University", "NB", "University"),
    ("St. Thomas University", "NB", "University"),
    ("New Brunswick Community College", "NB", "College"),

    # Newfoundland and Labrador
    ("Memorial University of Newfoundland", "NL", "University"),
    ("College of the North Atlantic", "NL", "College"),

    # PEI
    ("University of Prince Edward Island", "PE", "University"),
    ("Holland College", "PE", "College"),

    # Yukon / NWT / Nunavut
    ("Yukon University", "YT", "University"),
    ("Aurora College", "NT", "College"),
    ("Nunavut Arctic College", "NU", "College"),
]

CATEGORIES = [
    ("Tutoring", "tutoring", "service", "book-open"),
    ("Grad Photos", "grad-photos", "service", "camera"),
    ("Moving Help", "moving", "service", "truck"),
    ("Meal Prep", "meal-prep", "service", "restaurant"),
    ("Notes & Study", "notes", "service", "document-text"),
    ("Fitness Coaching", "fitness", "service", "fitness"),
    ("Hair & Beauty", "beauty", "service", "cut"),
    ("Ride Share", "rides", "service", "car"),
    ("Textbooks", "textbooks", "rental", "library"),
    ("Storage", "storage", "rental", "cube"),
    ("Bikes", "bikes", "rental", "bicycle"),
    ("Electronics", "electronics", "rental", "phone-portrait"),
    ("Kitchen Gear", "kitchen", "rental", "cafe"),
    ("Study Guides", "guides", "guide", "school"),
    ("How-Tos", "how-tos", "guide", "bulb"),
]

PROVINCES = [
    ("AB", "Alberta"), ("BC", "British Columbia"), ("MB", "Manitoba"),
    ("NB", "New Brunswick"), ("NL", "Newfoundland and Labrador"),
    ("NS", "Nova Scotia"), ("NT", "Northwest Territories"),
    ("NU", "Nunavut"), ("ON", "Ontario"), ("PE", "Prince Edward Island"),
    ("QC", "Quebec"), ("SK", "Saskatchewan"), ("YT", "Yukon"),
]
