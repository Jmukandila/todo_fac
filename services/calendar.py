from datetime import datetime, time, timezone
from icalendar import Calendar, Event


def generate_project_ical(projet):
    """
    Génère un calendrier iCalendar (.ics) pour un projet ECE et ses tâches associées.
    Permet aux étudiants de synchroniser leurs échéances avec Microsoft Outlook ou Teams.
    """
    cal = Calendar()
    cal.add("prodid", "-//ECE Paris//ECE Project Hub//FR")
    cal.add("version", "2.0")
    cal.add("x-wr-calname", f"ECE - {projet.titre}")
    cal.add("x-wr-caldesc", projet.description or f"Projet ECE : {projet.titre}")

    # Événement global : Date de rendu du projet (si définie)
    if hasattr(projet, "date_rendu") and projet.date_rendu:
        event = Event()
        event.add("summary", f"🎯 JALON FINAL : Rendu du projet {projet.titre}")
        event.add("description", f"Date limite finale du projet {projet.titre}.\nMajeure/Promo : {getattr(projet, 'majeure', '')}")
        event.add("dtstart", datetime.combine(projet.date_rendu, time(23, 59)))
        event.add("dtend", datetime.combine(projet.date_rendu, time(23, 59)))
        event.add("dtstamp", datetime.now(timezone.utc))
        cal.add_component(event)

    # Événements pour chaque tâche avec date d'échéance
    for tache in projet.taches:
        if tache.date_echeance:
            event = Event()
            summary = f"[{'Fait' if tache.statut == 'termine' else 'À faire'}] {tache.titre}"
            desc = f"Tâche du projet '{projet.titre}'\nPriorité: {tache.priorite}\n"
            if tache.assigne_a:
                desc += f"Assigné à: {tache.assigne_a.nom}\n"
            if tache.description:
                desc += f"\nDétails: {tache.description}"

            event.add("summary", summary)
            event.add("description", desc)
            event.add("dtstart", datetime.combine(tache.date_echeance, time(18, 0)))
            event.add("dtend", datetime.combine(tache.date_echeance, time(19, 0)))
            event.add("dtstamp", datetime.now(timezone.utc))
            cal.add_component(event)

    return cal.to_ical()
