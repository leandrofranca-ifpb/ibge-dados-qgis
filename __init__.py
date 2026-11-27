# -*- coding: utf-8 -*-
"""
/***************************************************************************
 Dados do IBGE
                                 A QGIS plugin
 Automates downloading, joining, and mapping IBGE Brazilian Census data.
                              -------------------
        begin                : 2026-11-26
        copyright            : (C) 2026 by Leandro França (IFPB)
        email                : leandro.franca@ifpb.edu.br
 ***************************************************************************/

/***************************************************************************
 *                                                                         *
 *   This program is free software; you can redistribute it and/or modify  *
 *   it under the terms of the GNU General Public License as published by  *
 *   the Free Software Foundation; either version 3 of the License, or     *
 *   (at your option) any later version.                                   *
 *                                                                         *
 ***************************************************************************/
"""


def classFactory(iface):
    from .plugin import DadosIBGEPlugin
    return DadosIBGEPlugin(iface)
