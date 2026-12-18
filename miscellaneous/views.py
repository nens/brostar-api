from django.shortcuts import render


### Berichten hulp views
## General
def berichten_index(request):
    """View for the berichten-hulp page"""
    return render(request, "miscellaneous/berichten_index.html")


def berichten_uitleg(request):
    """View for the berichten-hulp page"""
    return render(request, "miscellaneous/berichten_uitleg.html")


## GMW
def berichten_gmw(request):
    """View for the berichten-hulp page"""
    return render(request, "miscellaneous/berichten_gmw.html")


def berichten_gmw_bestaand(request):
    """View for the berichten-hulp page"""
    return render(request, "miscellaneous/berichten_gmw2.html")


def berichten_gmw_gebeurtenissen(request):
    """View for the berichten-hulp page"""
    return render(request, "miscellaneous/berichten_gmw3.html")


def berichten_gmw_gebeurtenissen_peilbuis(request):
    """View for the berichten-hulp page"""
    return render(request, "miscellaneous/berichten_gmw3a.html")


def berichten_gmw_gebeurtenissen_filter(request):
    """View for the berichten-hulp page"""
    return render(request, "miscellaneous/berichten_gmw3b.html")


def berichten_gmw_gebeurtenissen_organisatie(request):
    """View for the berichten-hulp page"""
    return render(request, "miscellaneous/berichten_gmw3c.html")


def berichten_gmw_correctie(request):
    """View for the berichten-hulp page"""
    return render(request, "miscellaneous/berichten_gmw4.html")


## GLD
def berichten_gld(request):
    """View for the berichten-hulp page"""
    return render(request, "miscellaneous/berichten_gld.html")


def berichten_gld_bestaand(request):
    """View for the berichten-hulp page"""
    return render(request, "miscellaneous/berichten_gld2.html")


def berichten_gld_correctie(request):
    """View for the berichten-hulp page"""
    return render(request, "miscellaneous/berichten_gld3.html")


## GMN
def berichten_gmn(request):
    """View for the berichten-hulp page"""
    return render(request, "miscellaneous/berichten_gmn.html")


def berichten_gmn_bestaand(request):
    """View for the berichten-hulp page"""
    return render(request, "miscellaneous/berichten_gmn2.html")


def berichten_gmn_correctie(request):
    """View for the berichten-hulp page"""
    return render(request, "miscellaneous/berichten_gmn3.html")


## GAR
def berichten_gar(request):
    """View for the berichten-hulp page"""
    return render(request, "miscellaneous/berichten_gar.html")


def berichten_gar_bestaand(request):
    """View for the berichten-hulp page"""
    return render(request, "miscellaneous/berichten_gar2.html")


## FRD
def berichten_frd(request):
    """View for the berichten-hulp page"""
    return render(request, "miscellaneous/berichten_frd.html")


def berichten_frd_bestaand(request):
    """View for the berichten-hulp page"""
    return render(request, "miscellaneous/berichten_frd2.html")
